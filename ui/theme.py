"""Central appearance applier.

Single entry point for switching the app between Light, Dark, and Auto
(follows the system) themes. Selects the right QPalette + QSS for the app,
and asks the MainWindow to update its masthead and native title-bar.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QPalette
from PyQt6.QtWidgets import QApplication

from core.logger import get_logger
from ui import light_styles, neutral_styles, styles
from ui.light_styles import LIGHT_STYLESHEET, make_light_palette
from ui.neutral_styles import NEUTRAL_STYLESHEET, make_neutral_palette
from ui.styles import APP_STYLESHEET, make_dark_palette

if TYPE_CHECKING:
    from ui.main_window import MainWindow

log = get_logger(__name__)

APPEARANCE_LIGHT   = "light"
APPEARANCE_DARK    = "dark"
#: The third appearance: a light-grey working environment with no colour
#: anywhere in the interface. Its values live in :mod:`ui.neutral_styles`.
APPEARANCE_NEUTRAL = "neutral"
APPEARANCE_AUTO    = "auto"

VALID_APPEARANCES = (APPEARANCE_LIGHT, APPEARANCE_DARK, APPEARANCE_NEUTRAL,
                     APPEARANCE_AUTO)

#: The concrete appearances — the answers :func:`active_mode` can give. AUTO is
#: not here: it is a *setting*, and resolves to one of these.
#:
#: NEUTRAL is not something AUTO can resolve to: the OS reports light or dark
#: and has no third scheme to follow, so Neutral is only ever reached by asking
#: for it by name.
CONCRETE_APPEARANCES = (APPEARANCE_LIGHT, APPEARANCE_DARK, APPEARANCE_NEUTRAL)

#: How an appearance is RECOGNISED on screen, rather than guessed at.
#:
#: Each entry is the set of palette colours that appearance paints and no other
#: does — its fingerprint. :func:`active_mode` looks the live palette up in
#: here, so the answer is an identification, not a measurement of how light a
#: pixel happens to be.
#:
#: Two roles, in this order, because one of them can legitimately be overridden
#: under us: ``ui.widgets._apply_groupbox_surface`` repaints a QGroupBox's
#: Window role with the light theme's surface colour, so a widget *inside* a
#: group box inherits a Window colour that belongs to no appearance's
#: fingerprint. WindowText is never overridden that way and settles it.
#:
#: **Adding a third appearance is adding a row here.** Nothing else in the app
#: needs to learn about it, which is the whole point of this table: at L* 93 a
#: light-grey theme is indistinguishable from Light to any lightness threshold,
#: and identical to it to none of these fingerprints.
_FINGERPRINTS: "dict[str, dict[QPalette.ColorRole, str]]" = {
    APPEARANCE_LIGHT: {
        QPalette.ColorRole.Window:     light_styles.LM_BG_WINDOW,
        QPalette.ColorRole.WindowText: light_styles.LM_TEXT_MAIN,
    },
    APPEARANCE_DARK: {
        QPalette.ColorRole.Window:     styles.BG_PANEL,
        QPalette.ColorRole.WindowText: styles.TEXT_MAIN,
    },
    # THE ROW THIS TABLE WAS BUILT FOR. Neutral's window is L* 90 and its
    # panel L* 93: every lightness threshold the app ever used (127, 128, 150)
    # calls that "light". Only an identification tells the two apart, and this
    # is it.
    APPEARANCE_NEUTRAL: {
        QPalette.ColorRole.Window:     neutral_styles.NM_BG_WINDOW,
        QPalette.ColorRole.WindowText: neutral_styles.NM_TEXT_MAIN,
    },
}

#: The role order :func:`active_mode` consults. Window first: it is what the
#: sites that ask this question have always read, and it is the one the two
#: appearances differ in most.
_FINGERPRINT_ROLES = (QPalette.ColorRole.Window, QPalette.ColorRole.WindowText)


#: Whether each concrete appearance paints a DARK ground. DECLARED, not
#: measured — the same principle as :data:`_FINGERPRINTS`, and it needs the
#: same one-line edit per appearance.
#:
#: A handful of sites genuinely have only two answers to give, because
#: something outside ChromIQ offers only two: macOS's native title bar has
#: ``NSAppearanceNameAqua`` and ``NSAppearanceNameDarkAqua`` and no third.
#: Those sites ask :func:`has_dark_ground` — which KIND of appearance is this —
#: instead of testing the name against ``"light"``, which a light-grey third
#: appearance would fail while needing the light answer.
_DARK_GROUND: "dict[str, bool]" = {
    APPEARANCE_LIGHT:   False,
    APPEARANCE_DARK:    True,
    # Light-grey, so the light answer — this is the row that keeps a black
    # native title bar off a light-grey window.
    APPEARANCE_NEUTRAL: False,
}


#: ``{role: {rgb: mode}}`` — :data:`_FINGERPRINTS` inverted for lookup. Built
#: once at import because the table is static; call
#: :func:`_rebuild_fingerprint_index` after adding a row to it.
_MODE_BY_RGB: "dict[QPalette.ColorRole, dict[int, str]]" = {}


def _rebuild_fingerprint_index() -> None:
    _MODE_BY_RGB.clear()
    for role in _FINGERPRINT_ROLES:
        _MODE_BY_RGB[role] = {QColor(hexes[role]).rgb(): mode
                              for mode, hexes in _FINGERPRINTS.items()}


_rebuild_fingerprint_index()

#: Only reached for a palette no ChromIQ appearance painted. 128 is the middle
#: of the three thresholds the seven sites used, and gives the same answer as
#: all three for every palette they were ever handed.
_UNRECOGNISED_MIDPOINT = 128


def active_mode(palette: "QPalette | None" = None) -> str:
    """Which appearance is on screen right now — 'light' or 'dark'.

    THE ONE PLACE THAT ANSWERS "WHICH THEME IS THIS?". Seven sites used to work
    it out for themselves by measuring how light a background was, against three
    different thresholds (127, 128, 150). That is not a question a pixel can
    answer: two appearances can share a lightness, and a light-grey third one
    would read as Light to every threshold in the app while needing none of
    Light's assets. So this identifies the palette instead of measuring it.

    ``palette`` defaults to the application palette, which is what
    :func:`apply_appearance` sets and therefore the app-wide answer. Pass a
    widget's own palette only where the question really is about that widget's
    ground.

    This deliberately reads the LIVE palette rather than the stored setting.
    Several callers run inside a ``PaletteChange`` event — the palette has
    already changed at that point, and the setting may not have been written
    yet (or at all: a preview, a dialog, a test that paints a palette directly).

    An unrecognised palette — one ChromIQ did not paint — falls back to the
    historical lightness rule so nothing that works today stops working. That
    branch cannot tell a third appearance from Light, which is exactly why
    every appearance the app ships must appear in :data:`_FINGERPRINTS`;
    ``tests/test_theme_is_asked_not_guessed.py`` fails if one does not.
    """
    if palette is None:
        app = QApplication.instance()
        if app is None:
            return APPEARANCE_DARK          # the historical default, unchanged
        palette = app.palette()
    for role in _FINGERPRINT_ROLES:
        mode = _MODE_BY_RGB[role].get(palette.color(role).rgb())
        if mode is not None:
            return mode
    # Not one of ours. Guess, and say so in the log — this is the only guess
    # left in the app and it should be loud enough to notice.
    window = palette.color(QPalette.ColorRole.Window)
    guess = (APPEARANCE_LIGHT if window.lightness() > _UNRECOGNISED_MIDPOINT
             else APPEARANCE_DARK)
    log.debug("active_mode: unrecognised palette (window=%s) — guessing %s",
              window.name(), guess)
    return guess


def is_dark(palette: "QPalette | None" = None) -> bool:
    """``active_mode(...) == 'dark'`` — for the sites that only need the flag.

    A named opposite of "light" rather than "not light": when a third
    appearance lands, ``not is_dark()`` and ``is_light()`` stop being the same
    question, and code that says which one it meant will not have to be read
    twice.
    """
    return active_mode(palette) == APPEARANCE_DARK


def is_light(palette: "QPalette | None" = None) -> bool:
    """``active_mode(...) == 'light'``. See :func:`is_dark`."""
    return active_mode(palette) == APPEARANCE_LIGHT


def accept_mode(mode: str, default: str = APPEARANCE_DARK) -> str:
    """Keep the appearance a component was handed — whole.

    THE ONE PLACE A BROADCAST APPEARANCE IS ADMITTED. Sixteen components used
    to open with ``self._mode = "light" if mode == "light" else "dark"``. That
    reads like validation and is not: it is a *fold*. It has room for two
    answers and quietly files everything else under Dark, so an appearance
    :func:`apply_appearance` broadcast correctly to all twenty-one
    ``set_appearance`` implementations would have been thrown away by sixteen
    of them — a light-grey window with a dark masthead, a dark tab bar, a dark
    tool popup and a dark TIFF preview.

    The defensive purpose is kept and the ceiling is not: any appearance listed
    in :data:`CONCRETE_APPEARANCES` survives, anything else becomes ``default``.
    **Adding a third appearance is adding it to that tuple** — the same shape
    as adding a row to :data:`_FINGERPRINTS`, and nothing downstream of the
    door needs to learn its name to carry it.

    With today's two appearances this is exactly what the fold did:
    ``'light'`` → ``'light'``, ``'dark'`` → ``'dark'``, and anything else
    (``'auto'``, ``''``, ``None``, a typo) → ``'dark'``.

    This says nothing about what a component should then PAINT. A component
    that still picks its colours with ``X if self._mode == "light" else Y``
    will paint a third appearance in Y — but it now knows which appearance it
    is in, which is the difference between a value that can be added and one
    that was destroyed on arrival.
    """
    return mode if mode in CONCRETE_APPEARANCES else default


def has_dark_ground(mode: str) -> bool:
    """Does this named appearance paint a dark ground?

    For the few sites whose answer really is binary because something outside
    ChromIQ offers only two — see :data:`_DARK_GROUND`. Such a site must not
    ask ``mode == "light"``: a light-grey third appearance is not called
    "light", would take the dark branch, and would put a black native title bar
    over a light-grey window.

    Takes a mode NAME, not a palette: the caller already has the appearance it
    was handed, and may be acting on it before it is on screen.
    :func:`is_dark` is the palette-side sibling.

    An appearance not in the table is treated as dark — the historical default,
    and what every caller did with an unrecognised value before.
    """
    return _DARK_GROUND.get(mode, True)


def resolve_mode(setting: str) -> str:
    """Return the concrete appearance for the given setting value.

    A setting that already names one of :data:`CONCRETE_APPEARANCES` — light,
    dark or neutral — passes straight through. Auto consults Qt's
    QStyleHints.colorScheme(), which reports light or dark and knows nothing of
    a third scheme, so Auto never resolves to Neutral. If the platform reports
    Unknown, fall back to 'dark' (the historical default).
    """
    if setting in CONCRETE_APPEARANCES:
        return setting          # already concrete — light, dark, or a future one
    app = QApplication.instance()
    if app is None:
        return APPEARANCE_DARK
    try:
        scheme = app.styleHints().colorScheme()
    except Exception:
        return APPEARANCE_DARK
    if scheme == Qt.ColorScheme.Light:
        return APPEARANCE_LIGHT
    return APPEARANCE_DARK


#: ``{mode: (stylesheet, palette factory)}`` — what each concrete appearance
#: PAINTS. A table rather than ``LIGHT_STYLESHEET if mode == "light" else
#: APP_STYLESHEET``, for the same reason :data:`_FINGERPRINTS` is a table: that
#: expression had room for two answers and gave the dark sheet to everything
#: else, so a third appearance would have arrived as a light-grey palette
#: wearing the dark stylesheet. Adding an appearance is adding a row.
_APPEARANCE_STYLE: "dict[str, tuple[str, object]]" = {
    APPEARANCE_LIGHT:   (LIGHT_STYLESHEET,   make_light_palette),
    APPEARANCE_DARK:    (APP_STYLESHEET,     make_dark_palette),
    APPEARANCE_NEUTRAL: (NEUTRAL_STYLESHEET, make_neutral_palette),
}


def apply_appearance(
    app: QApplication,
    main_window: "MainWindow | None",
    setting: str,
) -> str:
    """Apply palette + stylesheet for `setting`.

    `setting` is one of :data:`VALID_APPEARANCES` — 'light', 'dark', 'neutral'
    or 'auto'. Returns the resolved concrete mode, one of
    :data:`CONCRETE_APPEARANCES`. Safe to call multiple times.
    """
    if setting not in VALID_APPEARANCES:
        log.warning("Unknown appearance %r — falling back to auto", setting)
        setting = APPEARANCE_AUTO
    mode = resolve_mode(setting)
    try:
        stylesheet, make_palette = _APPEARANCE_STYLE[mode]
    except KeyError:
        # A concrete appearance with no row here paints nothing of its own.
        # Loud, not silent: a quiet fall-through to Dark is precisely the fold
        # this table replaced. `tests/test_neutral_appearance.py` fails first.
        log.error("No style registered for appearance %r — using dark", mode)
        stylesheet, make_palette = _APPEARANCE_STYLE[APPEARANCE_DARK]
    # Setting an app-wide stylesheet forces Qt to re-polish *every* existing
    # widget — ~2 s for our ~2500-widget tree on a cold start. At launch this
    # runs twice with the same resolved mode: once before the window exists (to
    # seed the QSS so widgets polish correctly as they are built) and once after
    # (to sync window-only chrome). The second call would re-polish the whole
    # tree against a stylesheet that is already in effect. Skip that redundant
    # re-polish when the QSS is unchanged; a genuine theme switch changes the
    # string and still applies in full. apply_theme() below always runs so the
    # window-only bits (macOS native title bar, masthead, per-tab accents) sync
    # regardless of whether the app-wide QSS was touched.
    if app.styleSheet() != stylesheet:
        app.setPalette(make_palette())
        app.setStyleSheet(stylesheet)
    if main_window is not None and hasattr(main_window, "apply_theme"):
        main_window.apply_theme(mode)
    log.debug("Appearance applied: setting=%s mode=%s", setting, mode)
    return mode


# ----------------------------------------------------------------------
# What a colour becomes in the appearance that is on screen
# ----------------------------------------------------------------------
#: The three ink levels the Neutral token table offers, by name.
_NEUTRAL_INK = {
    "main":  neutral_styles.NM_TEXT_MAIN,    # 14.69:1 on the panel
    "dim":   neutral_styles.NM_TEXT_DIM,     # 12.13:1
    "faint": neutral_styles.NM_TEXT_FAINT,   #  8.13:1 — tertiary, still reads
}


def accent_for(colour: str, mode: "str | None" = None) -> str:
    """The value to paint where ``colour`` is an ACCENT.

    **Neutral has ONE accent.** The five tab hues, the six tool-dialog accents
    and the app's magenta all collapse to :data:`ui.neutral_styles.NM_ACTION`
    there, because the handoff's Index draft says so: a focus ring, a tick and
    a primary fill mean "here" and "on", never "which tab you are in".

    For Light and Dark this returns its argument **unchanged**. That is the
    whole point of the shape: it can be put in front of every accent site in
    the app without moving a single pixel of the two shipped appearances, and
    a hash comparison proves it.

    ``mode`` is the appearance NAME when the caller already has one (a dialog
    that resolved its setting, a component handed one by ``set_appearance``).
    Left out, the live application palette answers — see :func:`active_mode`.
    """
    if (mode or active_mode()) == APPEARANCE_NEUTRAL:
        return neutral_styles.NM_ACTION
    return colour


def app_accent(mode: "str | None" = None) -> str:
    """The APPLICATION's fill in ``mode``: what its own style sheet paints an
    untinted ``#primary`` and a default button with, in a window that has no
    accent of its own. Near-black in Light (Restore Factory Defaults' look,
    Basti 2026-09-26: the blue it used to be appeared nowhere else in the
    app), near-white in Dark, ACTION in Neutral."""
    return by_mode(light_styles.FALLBACK_FILL, styles.FALLBACK_FILL,
                   neutral_styles.NM_ACTION, mode)


def default_button_qss(accent: str, mode: "str | None" = None) -> str:
    """A window's rules for its DEFAULT button, filled in its own accent.

    The application sheets fill the default button (the one Return presses)
    in :func:`app_accent`. A window that has its own accent (a masthead, a
    tab) appends this so the fill takes that colour instead (Knut, #182
    5833776276, 5833983335). The label, hover and disabled values are the
    ones :func:`ui.widgets.tint_dialog_primary` gives a ``#primary`` button
    in a dialog, so a filled default and a tinted primary are one look.
    """
    from ui.default_button import default_fill_qss
    from ui.widgets import primary_hover, primary_label
    mode = mode or active_mode()
    accent = accent_for(accent, mode)
    if mode == APPEARANCE_NEUTRAL:
        nm = neutral_styles
        dis = ("transparent", nm.NM_DISABLED, nm.NM_DISABLED)
        plain = (nm.NM_BG_WIDGET, nm.NM_BORDER, nm.NM_TEXT_MAIN,
                 nm.NM_BG_HOVER, nm.NM_BORDER_HI)
    elif mode == APPEARANCE_LIGHT:
        ls = light_styles
        dis = ("#e8e6e1", accent, "#a8a4a0")
        plain = (ls.LM_BG_WIDGET, ls.LM_BORDER_HI, ls.LM_TEXT_MAIN,
                 "#e4e0da", "#a0a09a")
    else:
        dis = ("#1e1e1e", accent, "#484848")
        plain = (styles.NEUTRAL_BTN, styles.BORDER_HI, styles.TEXT_MAIN,
                 styles.NEUTRAL_BTN_HOVER, "#606060")
    return default_fill_qss(
        accent=accent, label=primary_label(mode),
        hover=primary_hover(accent, mode),
        dis_bg=dis[0], dis_border=dis[1], dis_fg=dis[2],
        plain_bg=plain[0], plain_border=plain[1], plain_fg=plain[2],
        plain_hover_bg=plain[3], plain_hover_border=plain[4])


def ink_for(colour: str, mode: "str | None" = None, *,
            level: str = "main") -> str:
    """The value to paint where ``colour`` is TEXT.

    Neutral's answer is dark ink at one of three levels — ``"main"``,
    ``"dim"``, ``"faint"`` — and never the original hue. Use it for the status
    greens, the warning ambers, the error reds and the magenta link: in a
    colourless theme those carry their meaning in the WORDS, and the handoff's
    glyph/row treatment, not in a hue.

    ``level`` picks how loud, and **none of the three is faint enough to read
    as disabled**: the tertiary value is 8.13:1 on the panel. Rule 3 —
    low contrast means "disabled" and nothing else — is why this function has
    no dimmer option than that.

    Light and Dark get their argument back untouched, exactly as
    :func:`accent_for` does.
    """
    if (mode or active_mode()) == APPEARANCE_NEUTRAL:
        return _NEUTRAL_INK.get(level, neutral_styles.NM_TEXT_MAIN)
    return colour


def ok_verdict_ink(mode: "str | None" = None) -> str:
    """The accent green for the WORDS of a good verdict ("Margins: OK").

    On Light the plain accent is too pale for text (1.5:1 on the panel), so
    there it is the darker green the small icons over the preview have
    (:func:`ui.tiff_preview.chip_icon_ink`); on Dark the accent itself (the
    owner, 2026-12-29). Give it to :func:`ui.widgets.set_ink`, which turns it
    into ink in Neutral, and ask again when the appearance changes.
    """
    if (mode or active_mode()) == APPEARANCE_LIGHT:
        from ui.tiff_preview import chip_icon_ink
        return chip_icon_ink(styles.SPEC_GREEN, APPEARANCE_LIGHT)
    return styles.SPEC_GREEN


def _is_warning_box(widget) -> bool:
    """Whether ``widget`` is the window's warning box (``QLabel#warning``)."""
    try:
        return widget is not None and widget.objectName() == "warning"
    except RuntimeError:          # a deleted Qt object
        return False


def link_colour(accent: str, mode: "str | None" = None, *,
                widget=None, warning: bool = False) -> str:
    """The colour of an in-app LINK: THE ONE RULE for every link in ui/.

    * Outside a box, the window's ``accent`` in Light and Dark, the way
      Preferences' "Website" link and the Profile run list's "click here"
      take their window's colour (Basti, 2026-12-13: a link in Qt's default
      blue appeared nowhere else).
    * Inside a warning box (``widget`` is a ``QLabel#warning``, or
      ``warning=True``), the box's own title colour instead, never the green
      or magenta accent on cream: Light ``LM_WARN_TITLE`` (#8a6500 on
      #fff8e1, 5.0:1), Dark the box's amber ``ACCENT_WARN``.
    * Neutral has no hues, so a link is main ink there, in a box or not.

    Every link is underlined as well (:func:`colour_links`), so it is never
    told apart by hue only.
    """
    mode = mode or active_mode()
    if mode == APPEARANCE_NEUTRAL:
        return ink_for(accent, mode)
    if warning or _is_warning_box(widget):
        if mode == APPEARANCE_LIGHT:
            return light_styles.LM_WARN_TITLE
        return styles.ACCENT_WARN
    return accent_for(accent, mode)


_A_TAG_RE = None


def colour_links(markup: str, accent: str, mode: "str | None" = None, *,
                 widget=None, warning: bool = False) -> str:
    """``markup`` with every ``<a ...>`` that names no colour painted in
    :func:`link_colour` and underlined. Applied AFTER ``tr()`` and
    ``format()``, so no catalogue key changes and no translation can lose
    the colour. Pass ``widget`` (the label the markup goes into) so a link in
    a warning box takes the box's colour."""
    import re
    global _A_TAG_RE
    if _A_TAG_RE is None:
        _A_TAG_RE = re.compile(r"<a\b([^>]*)>", re.IGNORECASE)
    colour = link_colour(accent, mode, widget=widget, warning=warning)
    style = f"color:{colour}; text-decoration: underline;"

    def one(m):
        attrs = m.group(1)
        if re.search(r"color\s*:", attrs, re.IGNORECASE):
            return m.group(0)
        sm = re.search(r"""style\s*=\s*(["'])""", attrs, re.IGNORECASE)
        if sm:
            k = sm.end()
            attrs = attrs[:k] + style + " " + attrs[k:]
        else:
            attrs = attrs + f' style="{style}"'
        return f"<a{attrs}>"
    return _A_TAG_RE.sub(one, markup)


def colour_document_links(doc, accent: str, mode: "str | None" = None, *,
                          warning: bool = False) -> int:
    """:func:`colour_links` for a document Qt built itself (``setMarkdown``):
    every anchor is painted in :func:`link_colour` and underlined. Returns
    how many anchor runs were painted."""
    from PyQt6.QtGui import QColor, QTextCharFormat, QTextCursor
    colour = QColor(link_colour(accent, mode, warning=warning))
    runs = []
    block = doc.begin()
    while block.isValid():
        it = block.begin()
        while not it.atEnd():
            frag = it.fragment()
            if frag.isValid() and frag.charFormat().isAnchor():
                runs.append((frag.position(), frag.length()))
            it += 1
        block = block.next()
    for pos, length in runs:
        cur = QTextCursor(doc)
        cur.setPosition(pos)
        cur.setPosition(pos + length, QTextCursor.MoveMode.KeepAnchor)
        fmt = QTextCharFormat()
        fmt.setForeground(colour)
        fmt.setFontUnderline(True)
        cur.mergeCharFormat(fmt)
    return len(runs)


def by_mode(light, dark, neutral, mode: "str | None" = None):
    """Pick a value per appearance.

    The shape that replaces ``X if mode == "light" else Y`` — a fold with room
    for two answers that files a third appearance under Dark, which is how a
    dark-theme constant ends up painted on a light-grey ground. Adding a fourth
    appearance is adding an argument here.

    **An appearance this function has never heard of gets Dark's value, in
    silence.** This paragraph used to claim the opposite — "every caller fails
    loudly rather than silently inheriting somebody else's value" — while the
    last line has always been ``.get(mode or active_mode(), dark)``. Measured in
    the beta-8 regression sweep (check J33): ``by_mode(..., "chartreuse")``
    returns the Dark value and says nothing. The claim was copied from here into
    ``ui/warning_sign.py``, where it was read as a safety property that did not
    exist. It is stated as it behaves now, in both places; raising instead is a
    change to a helper 29 sites call and belongs to whoever owns this module.
    """
    return {APPEARANCE_LIGHT: light,
            APPEARANCE_DARK: dark,
            APPEARANCE_NEUTRAL: neutral}.get(mode or active_mode(), dark)


def note_ink(mode: "str | None" = None) -> str:
    """The ink of a secondary note under a control.

    Never ``palette(mid)``: that role shades frames and is all but the ground's
    own colour in every appearance (1.25:1 in Light), so a note written in it
    cannot be read. Light takes its main ink on purpose: its dim one is under
    4.5:1 on the window ground.
    """
    from ui import light_styles, neutral_styles, styles
    return by_mode(light_styles.LM_TEXT_MAIN,   # 13.64:1 on #eeece8
                   styles.TEXT_NOTE,            #  8.19:1 on #181818
                   neutral_styles.NM_TEXT_DIM,  # 12.13:1 on #e2e2e2
                   mode)


def info_colours(mode: "str | None" = None) -> "dict[str, str]":
    """``{"bg", "text", "border"}`` of the app's information note in ``mode``:
    the colours the style sheets give ``QLabel#info`` (the Create Chart note
    box), for a note that is PAINTED rather than a label, such as the
    paper-filter note at the bottom of the two preset lists (Knut, #182
    5834773589, B8-1171). Neutral has one accent and no coloured note, so it
    answers what its ``QLabel#info`` is: the surface, the main ink and the
    border."""
    return by_mode(
        {"bg": light_styles.LM_INFO_BG, "text": light_styles.LM_INFO_TEXT,
         "border": light_styles.LM_INFO_BORDER},
        {"bg": styles.INFO_BG, "text": styles.SPEC_MAGENTA,
         "border": styles.SPEC_MAGENTA},
        {"bg": neutral_styles.NM_BG_SURFACE,
         "text": neutral_styles.NM_TEXT_MAIN,
         "border": neutral_styles.NM_BORDER},
        mode)


def accent_note_colours(accent: str,
                        mode: "str | None" = None) -> "dict[str, str]":
    """``{"bg", "text", "border"}`` of an information note in a TAB's accent
    rather than the app's magenta: the Change Order line under the open
    Profile run list, which the five tabs share and which follows the tab
    you are on, as the bar's ⓘ icons do (Basti, 2026-12-01).

    Made the way :func:`info_colours` relates to the magenta: the accent as
    the frame, a faint wash of it as the ground, and for the words the
    accent itself on Dark, a darkened accent on Light (the Print tab's amber
    or the Measure tab's green as written would not read on white). Neutral
    has one accent and no coloured note, so it answers :func:`info_colours`.
    """
    mode = mode or active_mode()
    if mode == APPEARANCE_NEUTRAL:
        return info_colours(mode)
    c = QColor(accent)
    if not c.isValid():
        return info_colours(mode)

    def mix(a: QColor, b: QColor, t: float) -> str:
        return QColor(round(a.red() + (b.red() - a.red()) * t),
                      round(a.green() + (b.green() - a.green()) * t),
                      round(a.blue() + (b.blue() - a.blue()) * t)).name()

    if mode == APPEARANCE_LIGHT:
        return {"bg": mix(QColor("#ffffff"), c, 0.08),
                "text": mix(QColor("#000000"), c, 0.58),
                "border": c.name()}
    return {"bg": mix(QColor("#000000"), c, 0.14),
            "text": c.name(),
            "border": c.name()}


def panel_border_qss(*, radius: int = 4, mode: "str | None" = None) -> str:
    """The plain, colourless rounded outline for a bare ``QFrame(StyledPanel)``.

    Sebastian photographed square corners on the section frames in the
    Reference values window (2026-09-20) while every other panel in ChromIQ is
    rounded. The cause: three ``QFrame`` instances call
    ``setFrameShape(QFrame.Shape.StyledPanel)`` and never set a stylesheet, so
    Fusion draws its native square bevel, while every rounded panel in the app
    gets its radius from an explicit per-widget rule. There is no app-wide
    ``QFrame`` rule to fall back on, and adding one is not the fix: roughly a
    dozen other ``QFrame`` instances in the app are ``HLine``/``VLine``
    separators, which Qt draws with a native sunken bevel that a stylesheet
    rule on ``QFrame`` overrides the instant it matches, with no equivalent
    rule of its own — every divider in the app would flatten. So this is
    reached explicitly, per affected frame, not injected globally.

    The values are measured against the nearest comparable section, not
    guessed: a bare ``StyledPanel`` here is an outline with no tint, the same
    shape ``QGroupBox`` already draws in all three appearance stylesheets
    (``ui/styles.py``, ``ui/light_styles.py``, ``ui/neutral_styles.py``) at
    ``border: 1px solid <BORDER>; border-radius: 4px``, which is why those are
    this function's defaults. The tinted "info box" family
    (:func:`info_box_qss`) was considered and rejected: those cards carry a
    background wash that a plain categorising section never had, and adding
    one here would be a redesign, not a corner fix.
    """
    border = by_mode(light_styles.LM_BORDER, styles.BORDER,
                     neutral_styles.NM_BORDER, mode)
    return f"QFrame {{ border: 1px solid {border}; border-radius: {radius}px; }}"
