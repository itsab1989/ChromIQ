"""Shared widget factory helpers."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from PyQt6.QtCore import QEvent, QModelIndex, QObject, QPointF, QRect, QRectF, QSize, QSortFilterProxyModel, Qt, QUrl
from PyQt6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPalette, QPen, QPixmap, QTextCursor

from core.i18n import tr
from core.macos_quit import (TOUCHES, let_quit_through, note_touch,
                             quit_over_windows)
from core.name_order import name_sort_key
from core.logger import get_logger
from core.platform_paths import default_output_root
import weakref

from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSizeGrip,
    QSizePolicy,
    QSpinBox,
    QStyle,
    QStyleOptionFrame,
    QLayout,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)


#: Chrome (frame + padding) kept around a label when the button is asked for its
#: MINIMUM width. The style's own figure — around 87 px with this stylesheet — is
#: what the button would like; this is what it needs to stay legible and framed
#: when a row is short of room. Below the first value a label starts to touch the
#: frame; the second is the absolute floor, which also covers a native alert
#: whose bezel is not the one the style described (Knut's sixth clipping report).
#: Kept as the floor a caller may rely on; the margin itself is _COMFORTABLE_CHROME.
_COMFORTABLE_CHROME = 40
_MIN_CHROME = 24

#: Marks the ``min-width`` rule this module adds, so a re-fit REPLACES its own
#: previous rule instead of appending another one after it.
#: The application stylesheet's own ``QPushButton { min-width }`` (ui/styles.py).
#: A fitted rule may raise a button above it, never drop it below.
_APP_MIN_BUTTON_WIDTH = 72

_FITTED_WIDTH_MARK = "/* chromiq-fitted-width */"

#: Where the last minimum this module set is remembered, so a re-fit can
#: replace its own number instead of treating it as somebody's decision.
_FITTED_MIN_PROP = "chromiq_fitted_min"

#: Every label a button can switch to ("Delete" / "Undo delete"), set with
#: :func:`reserve_button_labels`. :func:`fit_button_width` then fits the
#: WIDEST of them, whatever the button says at that moment, so a label that
#: arrives later by ``setText`` is never painted into a width measured for a
#: shorter one. Basti's beta-17 hand test: "NDO DELET", in Read single patches.
_LABELS_PROP = "chromiq_fit_labels"


def reserve_button_labels(btn, labels) -> None:
    """Keep *btn* wide enough for each of *labels*, not only its current text.

    For a button whose text changes with the state of its window (Start
    session / Stop session, Delete / Undo delete). Pass the labels already
    translated. The width is fitted at once and on every later re-fit
    (:class:`ButtonFontFilter` runs one on each Show and style change).
    """
    btn.setProperty(_LABELS_PROP, [str(t) for t in labels if t])
    fit_button_width(btn)


def _without_fitted_width(sheet: str) -> str:
    """*sheet* with any rule this module previously added removed."""
    if _FITTED_WIDTH_MARK not in sheet:
        return sheet
    kept, skip = [], False
    for line in sheet.splitlines():
        if line.strip() == _FITTED_WIDTH_MARK:
            skip = True
            continue
        if skip:
            skip = False          # the single rule line that follows the mark
            continue
        kept.append(line)
    return "\n".join(kept)


def _min_width_from(sheet: str) -> int:
    """The minimum width *sheet* itself declares, or 0 when it declares none.

    **Only the sheet.** Asking the widget would return the value of the rule we
    are about to replace — and asking ``minimumWidth()`` returns the number
    ``setMinimumWidth`` was just given, so the rule would never be written at
    all. That mistake cost three green tests: a stylesheet's ``min-width`` is
    what decides ``minimumSizeHint``, and without it a button falls back to the
    app-wide 72 px and clips its label again.
    """
    import re
    widths = [int(m) for m in re.findall(r"min-width:\s*(\d+)px", sheet)]
    return max(widths) if widths else 0


def _may_be_painted_by_the_platform(btn) -> bool:
    """Whether *btn* might be drawn in the SYSTEM font rather than the app's.

    Knut's sixth clipping report was a **native macOS alert**: it takes neither
    the application stylesheet nor the font every width had been computed from,
    so "DELETE RUN 4 PERMANENTLY" was a quarter of a letter short at each end.
    Being wide enough for either font is the fix — for those windows.

    For a button on a tab page it is not a fix, it is 38 px of dead width apiece
    (Sebastian, #130 2026-07-29). The application stylesheet reaches those, so
    its font is not a guess. A message box is the case that escapes it.
    """
    try:
        if btn.parentWidget() is None:
            # Not placed yet, so there is nothing to read. A button built loose
            # is usually on its way into a dialog — take the wider answer.
            return True
        win = btn.window()
        if isinstance(win, QMessageBox):
            return True
        # A QMessageBox built by another module may not be this class, but it
        # always carries the standard button box and no layout of our own.
        return win is not None and win.metaObject().className() in (
            "QMessageBox", "QErrorMessage", "QInputDialog")
    except Exception:      # noqa: BLE001 — sizing must never raise
        return True        # when in doubt, be the wider of the two


#: a button property: keep the label's case (a product name such as "i1Pro 2"), see
#: ButtonFontFilter.fit
KEEP_CASE_PROPERTY = "chromiq_keep_case"


def fit_button_width(btn) -> None:
    """Make sure *btn* is wide enough for the label it will actually paint.

    **The one place button widths are decided** (Knut, #130 2026-07-26). A
    button works out its own width from the font it has at the time — but
    :class:`ButtonFontFilter` then writes every button in capitals, which are
    wider. The button keeps its old width and paints the new, longer
    label into it, so the text is clipped at both ends. That is why pop-up
    buttons could come up with "…EPLACE THE STORED CHAR…".

    Widening is one-way: a button may grow to fit its text, never shrink below
    a width somebody set deliberately.
    """
    from PyQt6.QtCore import QSize
    from PyQt6.QtGui import QFontMetrics
    from PyQt6.QtWidgets import QStyle, QStyleOptionButton

    def _plain(s: str) -> str:
        return s.replace("&&", "\x00").replace("&", "").replace("\x00", "&")

    text = _plain(btn.text())
    alternatives = [_plain(t) for t in (btn.property(_LABELS_PROP) or [])]
    if not text and not alternatives:
        return
    # A width the code fixed deliberately is not ours to argue with. The "✕"
    # that clears the gamut comparison is `setFixedWidth(28)` so it matches the
    # browse button beside it — and the app-standard floor introduced for the
    # opposite problem promptly blew it up to 82 px (Sebastian, #130
    # 2026-07-29: *"I think this one is now too wide. It should have the same
    # width as the browse button with the folder icon that is right next to it
    # on its left."*). setFixedWidth is the clearest statement of intent there
    # is; nothing computed here outranks it.
    _QT_MAX = 16777215          # QWIDGETSIZE_MAX — "no maximum set"
    if 0 < btn.maximumWidth() < _QT_MAX:
        return
    font = btn.font()
    if font.capitalization() == QFont.Capitalization.AllUppercase:
        # QFontMetrics measures the characters given, not the capitalisation the
        # painter will apply — so measure what will really be drawn.
        text = text.upper()
        alternatives = [t.upper() for t in alternatives]
    # Measure against the WIDEST font this label could be painted in, not only
    # the one the widget currently has.
    #
    # Knut's sixth clipping report (#130, 2026-07-28) came with a screenshot,
    # and the screenshot settled it: the button was a **native macOS alert
    # button**, painted in the system font — not the Menlo the application
    # stylesheet asks for. A native alert does not take the app's QSS, so every
    # width computed from Menlo metrics was a width for a font that was never
    # used. Sometimes it was enough; on "DELETE RUN 4 PERMANENTLY" it was a
    # quarter of a letter short at each end, which is exactly what he saw.
    #
    # …but ONLY where the platform really might choose it (Sebastian, #130
    # 2026-07-29). The allowance was being applied to every button in the
    # application, and the system font is around 38 px wider than Menlo on a
    # label of this length — so four buttons in the Print Chart row asked for
    # 648 px inside a panel fixed at 580, and could not be made to fit however
    # the minimum was computed. A button inside the main window is painted by
    # the application stylesheet; its font is not a guess there, it is a fact. It
    # is the ALERT that escapes the stylesheet, so that is where the allowance
    # belongs.
    # THE DEFAULT BUTTON IS PAINTED BOLD (ui/default_button.py:
    # "QPushButton:default { font-weight: bold }"), but a style sheet's
    # pseudo-state never reaches btn.font(), so its label was measured in
    # the regular weight and clipped at both ends. Measured on screen, review
    # D of beta 12, Ukrainian slow-chart window: Inter 353 px regular, 361 px
    # bold, in a 393 px button that lost a letter at each end.
    try:
        if btn.isDefault() and not btn.property("chromiq_safe_default"):
            font = QFont(font)
            font.setBold(True)
    except Exception:      # noqa: BLE001 — sizing must never raise
        pass
    fm = QFontMetrics(font)
    if _may_be_painted_by_the_platform(btn):
        try:
            from PyQt6.QtGui import QFontDatabase
            base = QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont)
            # At ITS OWN size as well as ours. A native alert does not merely
            # swap the family — it paints in the system font at the system size,
            # which on macOS is larger than the 9 pt the application uses. The
            # fitter used to shrink the system font to the widget's size before
            # measuring, which is the one thing guaranteed to under-report the
            # very case it exists for.
            candidates = [base]
            sized = QFont(base)
            if font.pixelSize() > 0:
                sized.setPixelSize(font.pixelSize())
            elif font.pointSizeF() > 0:
                sized.setPointSizeF(font.pointSizeF())
            sized.setBold(font.bold())
            candidates.append(sized)
            for cand in candidates:
                cm = QFontMetrics(cand)
                if fm.horizontalAdvance("M" * 8) < cm.horizontalAdvance("M" * 8):
                    fm = cm
        except Exception:      # noqa: BLE001 — sizing must never raise
            pass
    # A label written over two lines is drawn as two lines, so what it needs is
    # the WIDEST line — not both of them laid end to end. Measuring the whole
    # string made "Print\nCurrent Page" ask for the width of "PrintCurrent
    # Page", which forced the Print Chart buttons far wider than they should be
    # and threw their text out of alignment (Knut, #131 2026-07-28).
    # Every label the button can show (reserve_button_labels), the current
    # one included: the widest decides.
    lines = [ln for t in [text, *alternatives] for ln in t.split("\n")]
    needed = max(fm.horizontalAdvance(line) for line in lines)
    try:
        opt = QStyleOptionButton()
        opt.initFrom(btn)
        opt.text = max(lines, key=fm.horizontalAdvance)
        want = btn.style().sizeFromContents(
            QStyle.ContentsType.CT_PushButton, opt,
            QSize(needed, fm.height()), btn).width()
    except Exception:      # noqa: BLE001 — sizing must never raise
        want = 0
    # ---- what the button MUST have, versus what it would LIKE ---------------
    #
    # These are two different numbers, and conflating them is what made the
    # buttons collide. Sebastian, #130 2026-07-29: *"the buttons in the print
    # chart tab are overlapping and wider than they would have to be for the
    # text they contain … the same seems true for the measure tab's 'start
    # measurement' button."* Both were true, and measurable: Print Chart
    # overlapped in three places by up to 47 px and Measure by 6 px, at every
    # window size.
    #
    # The cause was not the layout. The style asks for ~87 px of chrome around
    # the text, and four such buttons want 675 px in a panel that is 580 px
    # wide. Because the MINIMUM was set to that full decorative width, the row
    # could not compress — and a QHBoxLayout given less room than the sum of its
    # minimums lets its items overlap rather than shrink below them.
    #
    # So the minimum is now what the label genuinely needs — the widest line, in
    # the widest font it might be painted in, plus enough chrome to draw the
    # frame comfortably — while the style's roomier figure stays the *preferred*
    # width. A wide panel therefore looks exactly as before; a cramped one
    # tightens the buttons instead of stacking them on top of each other, and
    # the text still fits, which is the invariant the whole clipping saga was
    # about.
    # A FIXED margin, deliberately, not the style's own figure. Deriving it from
    # ``sizeFromContents`` made the answer depend on the ``min-width`` rule this
    # function had written the *previous* time it ran, so a button grew on its
    # second fit — 151 px, then 167 px, then stable. My own new test caught it.
    # A constant is stable by construction, and the style's roomier idea is
    # still what the layout uses when there is space, because that comes from
    # the size hint rather than from here.
    want = needed + _COMFORTABLE_CHROME
    icon = btn.icon()
    if icon is not None and not icon.isNull():
        want += btn.iconSize().width() + 6
    # Widening stays one-way for a width SOMEBODY ELSE set — but not for our
    # own. This runs again on every Show and StyleChange, and the font can
    # change between those: the Print Chart buttons ended up carrying a minimum
    # measured in Menlo while the application had since restyled them to Inter,
    # which is narrower. 38 px of the width each of them was holding belonged to
    # a font they no longer used, and four of them then would not fit their
    # panel (Sebastian, #130 2026-07-29). So a value this function set is
    # replaced by the current measurement, up or down; anything else is only
    # ever grown.
    fitted_before = btn.property(_FITTED_MIN_PROP)
    if fitted_before is not None and int(fitted_before) == btn.minimumWidth():
        btn.setMinimumWidth(want)
    elif btn.minimumWidth() < want:
        btn.setMinimumWidth(want)
    btn.setProperty(_FITTED_MIN_PROP, btn.minimumWidth())
    # …and let the button actually USE that minimum when its row is short of
    # room. A QPushButton's default horizontal policy is ``Minimum``, which
    # means "my size hint is the least I will accept": the layout may grow it
    # but never shrink it, so a fitted minimum is decoration and the row
    # overflows regardless. That is why Print Chart still overlapped after the
    # minimum had been brought down — the four buttons' HINTS came to 657 px in
    # a 580 px panel and none of them would give way.
    #
    # ``Preferred`` keeps the same hint — a roomy panel looks exactly as it did
    # — while allowing the layout to compress towards the minimum computed
    # above, which is the width the label genuinely needs.
    try:
        policy = btn.sizePolicy()
        if policy.horizontalPolicy() == QSizePolicy.Policy.Minimum:
            policy.setHorizontalPolicy(QSizePolicy.Policy.Preferred)
            btn.setSizePolicy(policy)
    except Exception:      # noqa: BLE001 — sizing must never raise
        pass
    # A stylesheet's own ``min-width`` decides the button's minimum size hint,
    # and it beats setMinimumWidth — which is why the app-wide 72 px rule kept
    # winning and pop-up buttons were still clipped after all of the above
    # (Knut, #131 2026-07-27: "I thought you made a global rule … why did it
    # now happen?"). Answering in the same language is what actually sticks.
    #
    # REPLACED, never appended: this runs again on every Show and StyleChange,
    # and appending left buttons carrying a stack of stale rules ("min-width:
    # 145px" followed by "min-width: 149px"), with the last one winning by
    # accident of order.
    #
    # And the rule carries the TEXT width, not the width computed above. A
    # stylesheet ``min-width`` is the minimum of the CONTENT box: Qt adds the
    # padding and the border on top of it. Writing the already-padded number
    # there counted the stylesheet's ``padding: 6px 18px`` twice, so a button
    # asking for 140 px ended up with a 178 px minimum — 38 px of thin air
    # apiece, which is precisely what stopped the Print Chart row fitting its
    # 580 px panel however the rest of the arithmetic was adjusted (Sebastian,
    # #130 2026-07-29).
    try:
        sheet = _without_fitted_width(btn.styleSheet() or "")
        # +2: the metrics used here and the ones the painter finally uses can
        # round apart by a pixel, and a label a pixel short is a clipped label.
        #
        # …and never BELOW the application's own standard button width. A rule
        # written here beats the app stylesheet in both directions, and on a
        # short label — the "✕" that closes the gamut view — it was quietly
        # shrinking a 72 px button to 10 px worth of content box. This function
        # exists to stop labels being clipped, not to make small buttons harder
        # to hit.
        declared = max(int(needed) + 2, _APP_MIN_BUTTON_WIDTH)
        if declared > _min_width_from(sheet):
            sheet = (f"{sheet}\n{_FITTED_WIDTH_MARK}\n"
                     f"QPushButton {{ min-width: {declared}px; }}")
        btn.setStyleSheet(sheet)
    except Exception:      # noqa: BLE001 — sizing must never raise
        pass


class ButtonFontFilter(QObject):
    """Writes every QPushButton in capitals as it is polished, and keeps it
    wide enough for the label its font produces.

    The family set here (Menlo) shows only on a button no style sheet reaches.
    In the application the sheet of the appearance decides, and in all three
    that is the interface's own font, Inter (Dark had Menlo until 4.3.137)."""

    #: Guards against the re-entry that a style change inside fit() would cause.
    _fitting: bool = False

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if ButtonFontFilter._fitting:
            return False
        kinds = (QEvent.Type.Polish, QEvent.Type.Show, QEvent.Type.StyleChange)
        if isinstance(obj, QPushButton) and event.type() in kinds:
            # Polish is when the font is swapped; Show and StyleChange are when
            # something ELSE may have restyled the button since — and a button
            # that has lost its width rule clips its label (Knut, #131, three
            # times). Re-fitting is idempotent: it only ever widens.
            ButtonFontFilter._fitting = True
            try:
                self.fit(obj)
            finally:
                ButtonFontFilter._fitting = False
        elif (event.type() in kinds and isinstance(obj, QWidget)
              and obj.isWindow()):
            # …and once for the WINDOW as a whole (Knut, #130 2026-07-28, after
            # a fifth clipping report: "the rules should prevent it for any and
            # all windows").
            #
            # Fitting each button on its own is not enough when the buttons sit
            # in a QDialogButtonBox: the box gives them ONE uniform width, taken
            # before the font swap widens them, and nothing asks it to measure
            # again. So the button knows how wide it should be and the box never
            # hears about it. Doing it here — every button in the window, then
            # re-activating every layout from the innermost outwards — is what
            # makes the rule hold without each dialog having to opt in.
            ButtonFontFilter._fitting = True
            try:
                self.fit_window(obj)
            finally:
                ButtonFontFilter._fitting = False
        return False

    @staticmethod
    def fit_window(win) -> None:
        """Fit every button in *win*, then let its layouts re-measure."""
        try:
            buttons = win.findChildren(QPushButton)
            if not buttons:
                return
            for btn in buttons:
                ButtonFontFilter.fit(btn)
            # Innermost outwards, so a button box re-measures before the dialog
            # it sits in is asked for its own size.
            seen = set()
            for btn in buttons:
                parent = btn.parentWidget()
                while parent is not None and id(parent) not in seen:
                    seen.add(id(parent))
                    lay = parent.layout()
                    if lay is not None:
                        lay.invalidate()
                        lay.activate()
                    if parent is win:
                        break
                    parent = parent.parentWidget()
        except Exception:      # noqa: BLE001 — sizing must never raise
            pass

    @staticmethod
    def fit(btn) -> None:
        """Give *btn* the app's button font, then the width that font needs.

        A button whose label is a product name written with a small first letter ("i1Pro 2")
        carries the property ``chromiq_keep_case`` (table safety review, 2026-11-19, SHOULD-B2):
        it keeps its case, because "I1PRO 2" is not the instrument's name.
        ``fit_button_width`` measures what the font will paint, so its width follows."""
        font = btn.font()
        font.setFamilies(["Menlo", "Consolas", "Courier New", "monospace"])
        font.setCapitalization(QFont.Capitalization.MixedCase
                               if btn.property(KEEP_CASE_PROPERTY)
                               else QFont.Capitalization.AllUppercase)
        btn.setFont(font)
        before = btn.minimumWidth()
        fit_button_width(btn)
        if btn.minimumWidth() != before:
            ButtonFontFilter.relayout_around(btn)

    @staticmethod
    def relayout_around(btn) -> None:
        """Let the layouts holding *btn* place it again, now that it is wider.

        **Widening a button that a layout has already placed does not move its
        neighbours.** The row keeps the positions it computed from the narrower
        widths and every button simply grows to the right, over the top of the
        one beside it. Sebastian, #130 2026-07-29: *"the buttons in the print
        chart tab are overlapping … the same seems true for the measure tab's
        'start measurement' button. Its right side seems to be below the stop
        button."* He was reading it exactly right — Print Chart overlapped in
        three places and Measure in one, at every window size.

        ``fit_window`` already did this, but only for objects that answer True
        to ``isWindow()``. A button on a tab page is not in a window that is
        being polished, so nothing ever asked its row to measure again. Doing it
        from the button itself covers both.

        Innermost outwards, so a row settles before the panel holding it is
        asked for its own size.
        """
        try:
            parent = btn.parentWidget()
            depth = 0
            while parent is not None and depth < 8:
                lay = parent.layout()
                if lay is not None:
                    lay.invalidate()
                    lay.activate()
                if parent.isWindow():
                    break
                parent = parent.parentWidget()
                depth += 1
        except Exception:      # noqa: BLE001 — sizing must never raise
            pass


#: How many lines of its own text every log panel in the app shows, unless the
#: user has dragged one to a different size. Knut, beta.120: *"only 6 lines of
#: text are visible, but showing 9 is better."*
LOG_VISIBLE_LINES = 9

#: How far a log may be dragged. Two lines is the smallest that still shows a
#: message and the one after it, so you can see something arrive — Basti asked
#: for one line less than the old floor of three. Forty is about as tall as a
#: log can get before it is the tab.
LOG_MIN_LINES = 2
LOG_MAX_LINES = 40

#: Every live log panel, so dragging one resizes them all — Basti: *"resizing
#: them on one tab should resize them on all"*. A weak set, so a log belonging
#: to a closed window is collected instead of being kept alive by this.
_LIVE_LOGS: "weakref.WeakSet" = weakref.WeakSet()

#: Set once, by the main window, so the helpers can read and write the user's
#: chosen size without every call site having to pass it down.
#: Named `_log`, not `log`: several functions here take a QPlainTextEdit
#: called `log` (`fit_log_height(log, …)`, `_max_lines_for(log)`), so a
#: module global of that name would be shadowed by a WIDGET inside them.
_log = get_logger(__name__)

_LOG_SETTINGS = None

#: The size currently ON SCREEN, which is not always the saved one: during a
#: drag the panels follow the mouse while the setting still holds the size the
#: drag started from. Without this, each mouse-move measured its delta against
#: the old value and the release saved that old value back — so a drag applied
#: itself and was then thrown away.
_LIVE_LINES: "int | None" = None


def refresh_log_panes_from_settings() -> None:
    """Re-read the saved size and apply it to every panel.

    Called after Restore Factory Defaults: the panels are showing a size the
    user chose, and the setting behind it has just been reset, so without this
    the reset would change the stored value and leave the screen alone.
    """
    global _LIVE_LINES
    _LIVE_LINES = None
    _apply_lines(log_visible_lines(), remember=False)


def bind_log_settings(settings) -> None:
    """Give the log helpers somewhere to remember the user's chosen size."""
    global _LOG_SETTINGS, _LIVE_LINES
    _LOG_SETTINGS = settings
    _LIVE_LINES = None          # re-read from whatever was just bound


def log_visible_lines() -> int:
    """The line count every log panel should use right now."""
    if _LIVE_LINES is not None:
        return _LIVE_LINES
    if _LOG_SETTINGS is None:
        return LOG_VISIBLE_LINES
    try:
        n = int(_LOG_SETTINGS.get("log_visible_lines", LOG_VISIBLE_LINES))
    except (TypeError, ValueError):
        return LOG_VISIBLE_LINES
    except RuntimeError:
        # "wrapped C/C++ object of type QSettings has been deleted". Reading a
        # preference must never take the window down, whatever happened to the
        # store underneath it — and a log line's height is the least important
        # thing in the app to be right about.
        _log.debug("the settings store went away while reading "
                   "log_visible_lines", exc_info=True)
        return LOG_VISIBLE_LINES
    return max(LOG_MIN_LINES, min(LOG_MAX_LINES, n))


def _max_lines_for(log) -> int:
    """The tallest this panel can be and still fit the space it lives in.

    Basti, beta.141: *"when I expand the log output field to maximum then at
    the bottom of it the border to the frame of the app's main window is gone
    and it looks strange."* Measured, it began long before the maximum — at 20
    lines the panel's bottom was already below the window, so it was being
    clipped and the margin under it went with it. There is no scroll area under
    a tab, so nothing was going to bring that back into view.

    The panel shares a column with the tab's header, its panels and the status
    line below it. Everything else in that column has a minimum height, and the
    sum of those minimums does not change when the panel is resized — so the
    room left for the panel is simply the column's height minus that sum. That
    makes the ceiling a property of the layout and the window's height, not of
    the panel's current size: shrinking and growing again lands back where it
    started, and making the window taller hands the space back.

    **Called only from :func:`_apply_lines` and :func:`refit_log_panes`, never
    from :func:`fit_log_height`.** That one also runs at polish and on every
    style change, when a tab's column can be a fraction of its final height for
    a pass — capping there read the transient geometry and pinned the Measure
    tab's log at six lines for the rest of the session, which is precisely the
    complaint the nine-line default exists to answer (Knut, beta.125: *"The log
    window at the bottom left still has only space for 6 lines of text"*). Tabs
    settle instead when they are first shown, through the tab-change re-fit.
    """
    try:
        pane = log.parentWidget()
        # The log sits inside the "log_container" wrapper (add_log_row), which
        # is exactly as tall as the log itself — measuring THAT as the column
        # made the ceiling equal the current size, so the panel could shrink
        # but never grow again (Sebastian, 2026-08-11: "i can't change its
        # size anymore, it stays small"). The column is the wrapper's parent.
        if pane is not None and pane.objectName() == "log_container":
            pane = pane.parentWidget()
        lay = pane.layout() if pane is not None else None
        # Only a panel that is actually on screen can be measured: a stacked
        # page that has never been shown reports a column height from before it
        # was laid out, and trusting it once collapsed every log to two lines.
        if lay is None or not log.isVisible() or pane.height() <= 0:
            return LOG_MAX_LINES
        # minimumSize() carries nested layouts too, so it does not matter how
        # deeply the panel is nested — only that it is somewhere in this column.
        others = lay.minimumSize().height() - log.minimumHeight()
        room = pane.height() - others
        # a column that shares its height itself says so (Create Chart)
        room = getattr(log, "_cq_ceiling", room)
        fm = log.fontMetrics()
        extra = int(log.document().documentMargin()) * 2 + log.frameWidth() * 2
        fits = (room - extra) // max(1, fm.lineSpacing())
        return max(LOG_MIN_LINES, min(LOG_MAX_LINES, int(fits)))
    except (RuntimeError, AttributeError, TypeError):
        return LOG_MAX_LINES        # a ceiling must never break a resize


def _fit_capped(log, n: int) -> None:
    """Size one panel to *n* lines, or to as many as its own column can show.
    A panel whose window shares its height itself is handed *n* as it is and
    sizes itself within that window (`after_log_fit`)."""
    try:
        if _owner_sizes(log):
            fit_log_height(log, max(LOG_MIN_LINES, int(n)))
            return
        fit_log_height(log, max(LOG_MIN_LINES, min(int(n), _max_lines_for(log))))
    except RuntimeError:                   # its C++ side is already gone
        pass


def fit_log_to_its_column(log) -> None:
    """Give *log* the size everyone's log has, or what its column's
    `_cq_ceiling` allows (`TabChart._share_the_module`)."""
    global _APPLYING
    if _APPLYING or not log.isVisible():
        return
    _APPLYING = True
    try:
        _fit_capped(log, log_visible_lines())
    finally:
        _APPLYING = False


def log_gives_way(log) -> None:
    """Make *log* smaller while its column is too low for its controls, and
    give it its size back when there is room again.

    A log was fitted when the window changed its size or a tab was opened,
    never when another module or one more option asked for room: it then kept
    about 120 px while buttons, fields and the heading above it were drawn
    lower than they need (4.3.135). For a column's `RoomWatch`. A log that
    was not made smaller here is left alone, so nothing moves where all fits.
    """
    global _APPLYING
    if _APPLYING or not log.isVisible():
        return
    pane = log.parentWidget()
    if pane is not None and pane.objectName() == "log_container":
        pane = pane.parentWidget()
    lay = pane.layout() if pane is not None else None
    if lay is None:
        return
    over = lay.minimumSize().height() > pane.height()
    if not over and not getattr(log, "_cq_gave_way", False):
        return
    _APPLYING = True
    try:
        want = log_visible_lines()
        _fit_capped(log, want)
        log._cq_gave_way = log.minimumHeight() < log_height_for_lines(log, want)
    finally:
        _APPLYING = False


def _apply_lines(n: int, *, remember: bool) -> int:
    """Give every panel *n* lines, each capped by what its own column can show.

    *remember* is the difference between the user **choosing** a size and the
    app **re-fitting** one, and only a choice may change the shared value. A
    re-fit runs on every window resize and every tab change; if it wrote back
    what it had computed, one moment when some panel happened to be small would
    become the size of every panel from then on. That is not hypothetical — the
    release gate showed Create Chart's log at three lines in a run where the
    file that tests it passes on its own.
    """
    global _LIVE_LINES, _APPLYING
    if _APPLYING:               # see _APPLYING
        return n
    _APPLYING = True
    try:
        # The tab on screen sets how far the drag can go — it is the one the
        # user is watching, and the only one whose column can be measured.
        for widget in list(_LIVE_LOGS):
            try:
                # A log whose window shares its height itself (`after_log_fit`)
                # is never taller than that window gives it, so it does not cap
                # everyone else: the scanner window's log, squeezed to three
                # lines while "Advanced…" is open, held every log in the app
                # to five lines, and a drag UP on it saved 5 in place of the
                # user's 9 (release review r5 of 4.3.18, N-3).
                if widget.isVisible() and not _owner_sizes(widget):
                    n = min(n, _max_lines_for(widget))
            except RuntimeError:
                pass
        n = max(LOG_MIN_LINES, n)
        if remember:
            _LIVE_LINES = n
        # Tabs have different amounts of room — Measure gives its preview more
        # and its log less. So every panel follows the one chosen size but
        # stops at its own ceiling, and none of them is ever clipped. Tabs that
        # are hidden settle when they are shown; see refit_log_panes().
        for widget in list(_LIVE_LOGS):
            _fit_capped(widget, n)
        return n
    finally:
        _APPLYING = False


#: Set while a resize is being applied. Growing the panels can grow the
#: window's own minimum, which makes Qt resize the window, whose resizeEvent
#: asks for a refit — landing a second run inside the first, each shrinking the
#: other's result. Left unguarded, every request collapsed to the two-line floor.
_APPLYING = False


def refit_log_panes() -> None:
    """Re-apply the user's saved size within what the window can show now.

    Called when the main window is resized: making it taller should give back
    the size that was asked for, and making it shorter must not push the panel
    through the bottom of the frame.
    """
    if _APPLYING:
        return
    _apply_lines(log_visible_lines(), remember=False)


def set_log_visible_lines(n: int, *, save: bool = True) -> int:
    """Resize every log panel in the app at once, and remember the size.

    ``save=False`` is the middle of a drag: the panels move, but the setting is
    left alone until the mouse is released.

    Returns the value actually used, after clamping — the caller may want to
    show it, and a silently ignored request would read as a stuck drag.
    """
    n = _apply_lines(max(LOG_MIN_LINES, min(LOG_MAX_LINES, int(n))),
                     remember=True)
    # Save what was APPLIED, never what was asked for: a size the window could
    # not show is not a size the user chose, and storing it would make the
    # panel jump the next time the app opened on a taller screen.
    if save and _LOG_SETTINGS is not None:
        _LOG_SETTINGS.set("log_visible_lines", n)
    return n


class TailFollowLog(QPlainTextEdit):
    """A log panel that follows its tail only while the reader is at the bottom.

    A user verifying a profile, 2026-09-11: *"if you scroll up the output pane
    while its calculating, it forces it back down to the bottom every time the
    % goes up. Often programs fix this by only auto-scrolling if the scroll bar
    is already at the bottom."* She is describing the standard behaviour, and
    this is it: the view follows the newest line while it is already showing
    the newest line, and stops the moment the reader scrolls away from it. Scroll
    back down to the bottom and the next line starts it following again.

    **QPLAINTEXTEDIT ALREADY DOES THIS, AND WE WERE OVERRULING IT.** Measured
    on a plain, unmodified ``QPlainTextEdit`` (200 lines, a 60 px viewport):

        parked at the bottom, one-line append          value 198 == maximum 198
        parked at the bottom, two-block append         value 200 == maximum 200
        parked ONE line up, a 4000-char wrapped append value stays at 196,
                                                       maximum grows to 288

    So the base class holds the bottom when it is at the bottom and leaves the
    reader alone when it is not. The whole of her complaint is the 89 explicit
    ``ensureCursorVisible()`` calls this app makes after those appends, which
    overrule that judgement unconditionally. Making that ONE call conditional is
    the fix; everything else here keeps the condition honest.

    **THE THIRD MEASUREMENT IS WHY THERE IS NO TOLERANCE.** A reader parked at
    ``maximum - 1`` is a reader who has scrolled up, and Qt treats them as one.
    A slack of even a single line would have read them as "at the bottom" and
    dragged them down on the next line, which is the bug in a smaller font.
    ``is_at_bottom`` is therefore exact, and it can afford to be: a followed
    append lands on ``value == maximum`` precisely, and so does
    ``ensureCursorVisible()`` (measured, same run).

    **WHERE THE DECISION IS TAKEN.** "Am I at the bottom?" is asked of the
    document as it stands BEFORE the new text. For ``appendPlainText`` the two
    moments happen to agree, because Qt has already moved the value along with
    the maximum. For ``insertPlainText`` they do NOT: inserting four lines at
    the top of a document parked at the bottom leaves ``value 197`` against
    ``maximum 201``, so the same question asked afterwards says the reader has
    scrolled up when the reader has not moved. Asking first, and pinning the
    bottom afterwards, is what makes the answer mean the same thing at every
    door.

    ``ensureCursorVisible()`` is then the same question again: obeyed while
    following, ignored while not, so the 89 call sites need no changes at all.
    ``setTextCursor()`` is overridden for the same reason and is not
    hypothetical: the Create Chart tab rewrites its "Arranging colour patches:
    N%" line in place through the cursor, and handing Qt a cursor at the end of
    the document scrolls a reader parked at 0 all the way down (measured: 0 to
    197 in one call).

    No signal is connected to the scroll bar. That is deliberate and not just
    economy: ``ui/fade_scroll.py`` cost this project a shipped SIGSEGV by
    connecting ``rangeChanged`` to a lambda that captured ``self``, and
    ``tests/test_a_scrollbar_signal_never_takes_a_lambda.py`` exists because of
    it. Nothing here needs to hear from the scroll bar; it only ever asks.
    """

    #: A5 (4.3.50): the tab whose panel this is ("measure", "chart", ...). Set,
    #: every appended line also goes to the app log as ``panel: tab=... text=...``
    #: (in English where the catalogue knows the text, with the §M id where the
    #: line is a rendered message). "" = not mirrored.
    mirror_tab: str = ""
    #: True while a caller appends a line it has logged itself (no doubling)
    _mirror_skip: bool = False

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._following_tail = True

    def append_logged_elsewhere(self, text: str) -> None:
        """Append a line the caller already wrote to the app log itself."""
        self._mirror_skip = True
        try:
            self.appendPlainText(text)
        finally:
            self._mirror_skip = False

    def _mirror(self, text: str, is_html: bool = False) -> None:
        if self.mirror_tab and not self._mirror_skip:
            try:
                from core.question_log import panel_line
                panel_line(self.mirror_tab, text, is_html=is_html)
            except Exception:      # noqa: BLE001 - a log line never breaks a panel
                pass

    # -- the question -----------------------------------------------------
    def is_at_bottom(self) -> bool:
        """Whether the view is showing the end of the document right now.

        Exact, with no tolerance: see the class docstring for the measurement
        that rules one out.
        """
        sb = self.verticalScrollBar()
        return sb.value() >= sb.maximum()

    def is_following_tail(self) -> bool:
        """Whether the next line will scroll the view, or be left below it."""
        return self._following_tail

    def _append_through(self, call, *args) -> None:
        """Ask first, add the text, then pin the bottom when it was the bottom.

        The pin is redundant for ``appendPlainText``, where Qt has already done
        it, and is not for ``insertPlainText``, where Qt has not. Doing it once
        here makes the invariant this class's own rather than an undocumented
        behaviour of the base class, so the next append's question is answered
        by a document in a state this class put it in.
        """
        follow = self.is_at_bottom()
        call(*args)
        self._following_tail = follow
        if follow:
            sb = self.verticalScrollBar()
            sb.setValue(sb.maximum())

    # -- the ways text arrives --------------------------------------------
    def appendPlainText(self, text: str) -> None:          # noqa: N802
        self._append_through(super().appendPlainText, text)
        self._mirror(text)

    def appendHtml(self, html: str) -> None:               # noqa: N802
        self._append_through(super().appendHtml, html)
        self._mirror(html, is_html=True)

    def insertPlainText(self, text: str) -> None:          # noqa: N802
        self._append_through(super().insertPlainText, text)

    # -- a pane made shorter is not a reader scrolling away ----------------
    def resizeEvent(self, event) -> None:                  # noqa: N802
        """Keep showing the newest line through a resize.

        Qt keeps the FIRST visible line when the viewport changes height, so
        a pane at the bottom that is made shorter (a splitter dragged, the
        window shrunk) was left above its own end, and every later line
        landed out of sight: measured on screen in Read single patches,
        beta 17, value 27 of 29 after one drag of its divider.
        """
        follow = self.is_at_bottom()
        super().resizeEvent(event)
        if follow:
            sb = self.verticalScrollBar()
            sb.setValue(sb.maximum())

    # -- a fresh document starts at the top, which is also its bottom ------
    def clear(self) -> None:
        self._following_tail = True
        super().clear()

    def setPlainText(self, text: str) -> None:             # noqa: N802
        self._following_tail = True
        super().setPlainText(text)

    # -- an append after SOMETHING ELSE changed the document ----------------
    def append_knowing(self, text: str, following: bool) -> None:
        """Append *text* using an answer taken before the document changed.

        **A DOCUMENT THAT SHRANK ANSWERS THE QUESTION WRONG.**
        :func:`replace_log_line` removes a tracked line and then appends the new
        one, and it removes it with a ``QTextCursor`` of its own, so the append
        that follows asks "is the reader at the bottom?" of a document one line
        SHORTER than the one the reader was looking at. A reader parked at
        ``maximum - 1`` is at ``maximum`` by the time the question is asked, and
        gets dragged down by one line.

        Driven in a real window, 201 lines in a 420x90 pane, before this
        existed::

            parked at 195 of 196  ->  196 of 196   PULLED
            parked at 194 of 196  ->  194 of 196   left alone
            parked at   0 of 196  ->    0 of 196   left alone

        One line, once, on a notice that recurs when a file is reloaded rather
        than on a stream of percentage ticks. It is fixed anyway, because the
        class docstring above states in terms that a slack of a single line is
        "the bug in a smaller font", and a class that contradicts what it says
        about itself is worse than the line it costs.
        """
        super().appendPlainText(text)
        self._following_tail = following
        sb = self.verticalScrollBar()
        if following:
            sb.setValue(sb.maximum())

    # -- text that is rewritten rather than appended -----------------------
    def replace_last_line(self, text: str) -> None:
        """Rewrite the document's last line in place, under the same rule.

        **THE FLAG IS ONLY EVER REFRESHED AT AN APPEND DOOR, AND ONE PANE DOES
        NOT USE THOSE.** The Create Chart tab collapses targen's "Added N/M"
        seeding spam into one live "Arranging colour patches: N%" line, which it
        rewrites through a ``QTextCursor``: select the last line, remove it,
        insert the new text, hand the cursor back. None of that passes through
        ``appendPlainText``, so ``_following_tail`` kept whatever the LAST
        append left in it, and the guards on ``setTextCursor`` and
        ``ensureCursorVisible`` were then answering a question about a moment
        that had passed.

        Driven on screen in the real window, 2026-09-12: 200 lines of output
        with the reader at the tail (following), the first percentage line
        appended, the reader scrolls to the TOP, and the next tick threw them
        from 0 to 192 of 193. That is word for word the complaint this class was
        written for, at the one door it did not cover, and the test that covers
        this door could not see it because it scrolled up BEFORE the append
        rather than after it.

        The question is therefore asked here, of the document as it stands
        before the rewrite, and the answer is STORED before the cursor is handed
        back, because :meth:`setTextCursor` is what actually holds the view and
        it reads the flag. No pin is added afterwards: unlike
        :meth:`_append_through`, this door ends on ``setTextCursor``, which
        already scrolls to the end when following and puts the reader back where
        they were when not. A mutation pair proved the extra line killed
        nothing, and a line no test can reach is decoration.
        """
        self._following_tail = self.is_at_bottom()
        cur = self.textCursor()
        cur.movePosition(QTextCursor.MoveOperation.End)
        cur.select(QTextCursor.SelectionType.LineUnderCursor)
        cur.removeSelectedText()
        cur.insertText(text)
        self.setTextCursor(cur)

    # -- the two ways the view gets moved for you -------------------------
    def ensureCursorVisible(self) -> None:                 # noqa: N802
        if self._following_tail:
            super().ensureCursorVisible()

    def setTextCursor(self, cursor) -> None:               # noqa: N802
        if self._following_tail:
            super().setTextCursor(cursor)
            return
        sb = self.verticalScrollBar()
        where = sb.value()
        super().setTextCursor(cursor)
        sb.setValue(where)


#: The gap above a log panel, in pixels, and how much of it survives the log
#: being hidden. Both halves are needed: see ``add_log_row``.
LOG_GAP_TOTAL = 5
LOG_GAP_KEPT = 3


def add_log_row(layout, log, parent=None):
    """Append *log* to *layout* with the standard gap above it. Returns the wrapper.

    Every tab ends on the same line — **13 px above the window edge** — and has
    to go on doing so with Preferences → "Hide the log panel on every tab" in
    either position. That is harder than it sounds, because the gap above the
    log has to behave differently in the two states:

    * with the log **shown**, the whole 5 px sits between the buttons and the
      log, and the log's own bottom margin ends the tab;
    * with the log **hidden**, the buttons become the bottom-most thing, and
      they need *less* space below them than the log did — otherwise they hang
      lower than the log ever did.

    So the gap is split. ``LOG_GAP_KEPT`` (3 px) is a plain spacer that stays
    whatever happens. The remaining 2 px is the top margin of a wrapper named
    ``"log_container"``, which ``MainWindow._apply_log_visibility`` hides along
    with the log — so it goes when the log goes. With the log on the two halves
    add back up to 5 and nothing looks different from before.

    Measured, not derived: these buttons ask for ``setFixedHeight(36)`` and
    render at 42, because the application stylesheet's ``min-height`` still
    wins, and the 6 px overflow eats into the margin below them by a different
    amount in each layout. A gap read off the source is not the gap on screen.

    **The wrapper takes no stretch**, and neither should any caller add one:
    :func:`fit_log_height` pins the log's height (``min == max``, and the resize
    grip rewrites both), so a stretch cannot go into the log — the wrapper grows
    instead and leaves the log floating clear of the bottom edge.
    """
    layout.addSpacing(LOG_GAP_KEPT)
    wrapper = QWidget(parent if parent is not None else log.parentWidget())
    wrapper.setObjectName("log_container")
    inner = QVBoxLayout(wrapper)
    inner.setContentsMargins(0, LOG_GAP_TOTAL - LOG_GAP_KEPT, 0, 0)
    inner.setSpacing(0)
    inner.addWidget(log)
    layout.addWidget(wrapper)
    return wrapper


def fit_log_height(log, lines: "int | None" = None) -> None:
    """Size a log panel to exactly *lines* lines of the font it really has.

    A pixel number cannot promise a line count: the log's family and size come
    from the stylesheet, and a stylesheet reaches a widget only at polish — so a
    height set in ``__init__`` is measured against the wrong font. The tabs used
    to hard-code 67 px, which was about six lines and stayed six lines after the
    fix that was supposed to make it nine (Knut, beta.125: *"The log window at
    the bottom left still has only space for 6 lines of text"* — he was on
    Create Chart, and only the Measure tab had been changed).

    Call it once after polish and again on every style change. Never raises:
    a log that cannot be measured keeps whatever height it has.

    With *lines* left as None the user's own size is used, so every panel in
    the app follows one setting and dragging any of them moves them all. The
    log also registers itself here, which is why no call site had to change.
    """
    try:
        if lines is None:
            # Inside the try: it reads the settings store, which can be gone
            # (see `log_visible_lines`), and this function promises never to
            # raise into a caller that is only sizing a panel.
            lines = log_visible_lines()
    except Exception:      # noqa: BLE001
        lines = LOG_VISIBLE_LINES
    try:
        _LIVE_LOGS.add(log)
        LogResizeGrip.install(log)
    except (TypeError, RuntimeError):      # not a weak-referenceable widget
        pass
    try:
        was = log.height()
        h = log_height_for_lines(log, lines)
        changed = log.minimumHeight() != h
        log.setMinimumHeight(h)
        log.setMaximumHeight(h)
        # THE COLUMN COUNTS THE NEW HEIGHT AT ONCE (4.3.141). Qt tells the log's
        # own `log_container`; the column around it went on answering with the
        # least height it had kept from before, until its next pass. The rules
        # that share a column read that number together with the log's own
        # height and got it wrong by the difference: "Keep calm!" on the
        # Measure tab went and came back with every pass, and the whole window
        # was painted without end (German and French, 850 to 885 px high).
        holder = log.parentWidget()
        if (changed and holder is not None
                and holder.objectName() == "log_container"):
            holder.updateGeometry()
    except Exception:      # noqa: BLE001 — sizing must never raise
        return
    _tell_the_owner(log, lines, was)


#: Where a window that shares its log's height with something else (the
#: scanner window, while "Advanced…" is open) asks to be told that the log has
#: just been given the app-wide size. See :func:`after_log_fit`.
_AFTER_FIT = "_cq_after_fit"


def after_log_fit(log, method) -> None:
    """Call the bound *method* ``(lines, height_before)`` every time *log* is
    sized by :func:`fit_log_height`, which every app-wide refit goes through
    (a drag of ANY log's grip, a changed line count, Restore Factory Defaults,
    a window resize of the main window).

    Release review r5 of 4.3.18, N-3. The scanner window makes its log shorter
    while "Advanced…" is open on a short window, and every app-wide refit put
    it straight back to its full height until that window was next resized.
    Telling the owner after each fit lets it share the height again at once.

    Held through a weak reference, so a log never keeps its window alive and
    no closure capturing the window is parked on the widget.
    """
    try:
        setattr(log, _AFTER_FIT, weakref.WeakMethod(method))
    except (TypeError, RuntimeError):
        pass


def _owner_sizes(log) -> bool:
    """Whether a live window sizes *log* itself (`after_log_fit`)."""
    ref = getattr(log, _AFTER_FIT, None)
    return ref is not None and ref() is not None


def _tell_the_owner(log, lines: int, was: int) -> None:
    ref = getattr(log, _AFTER_FIT, None)
    method = ref() if ref is not None else None
    if method is None:
        return
    try:
        method(lines, was)
    except Exception:      # noqa: BLE001 — sizing must never raise
        _log.debug("a log's owner could not re-share its height",
                   exc_info=True)


def log_lines_shown(log) -> int:
    """How many lines *log* shows at the height it has now: the inverse of
    :func:`log_height_for_lines`, rounded to the nearest line."""
    fm = log.fontMetrics()
    extra = int(log.document().documentMargin()) * 2 + log.frameWidth() * 2
    return max(1, int(round((log.height() - extra)
                            / max(1, fm.lineSpacing()))))


def log_height_for_lines(log, lines: int) -> int:
    """The height, in pixels, at which *log* shows exactly *lines* lines of the
    font it really has: the arithmetic :func:`fit_log_height` applies, for a
    caller that has to know the number without setting it."""
    fm = log.fontMetrics()
    doc_margin = int(log.document().documentMargin()) * 2
    frame = log.frameWidth() * 2
    return fm.lineSpacing() * lines + doc_margin + frame


def log_can_give(log) -> int:
    """The pixels *log* stands above its least height (`LOG_MIN_LINES`), 0
    while it is hidden: what a column may count as room, however large the
    log happens to be."""
    if not log.isVisible():
        return 0
    return max(0, log.height() - log_height_for_lines(log, LOG_MIN_LINES))


class LogResizeGrip(QObject):
    """Lets a log panel be resized by dragging its top edge.

    Basti: *"the fields for log output became pretty big now. would it be
    possible to make them resizeable by the user (clicking and dragging) and
    the app should remember the size? … resizing them on one tab should resize
    them on all."*

    Implemented as an event filter rather than a handle widget on purpose. The
    five log panels sit in five differently-built layouts, and adding a widget
    above each one would mean touching all of them — the change with the most
    ways to go quietly wrong. Filtering the log's own events adds nothing to
    any layout and behaves identically everywhere.

    What the user sees: the cursor becomes a vertical resize arrow near the top
    edge of the log, and dragging there makes every log panel in the app taller
    or shorter together. The size is remembered, and Restore Factory Defaults
    puts it back to nine lines.
    """

    #: How close to the top edge counts as "on the handle", in pixels.
    GRAB_BAND = 6

    _INSTALLED = "_cq_log_grip"

    @classmethod
    def install(cls, log) -> None:
        """Attach one grip to *log*, once."""
        if getattr(log, cls._INSTALLED, None) is not None:
            return
        grip = cls(log)
        setattr(log, cls._INSTALLED, grip)
        log.installEventFilter(grip)
        log.setMouseTracking(True)
        if log.viewport() is not None:
            log.viewport().installEventFilter(grip)
            log.viewport().setMouseTracking(True)
        # Never over-write a tooltip a tab set for its own reasons — say this
        # only where there is nothing else to say.
        if log.toolTip():
            return
        log.setToolTip(tr(
            "Drag the top edge of this panel to make it taller or shorter. "
            "Every log panel in ChromIQ changes with it, the size is "
            "remembered, and “Restore Factory Defaults” in Preferences puts it "
            "back to nine lines."))

    def __init__(self, log) -> None:
        super().__init__(log)
        self._log = log
        self._dragging = False
        self._press_y = 0
        self._press_lines = LOG_VISIBLE_LINES
        #: How many lines THIS log showed when the drag began. Usually the
        #: setting, but not where a window has made its log shorter for a
        #: while (the scanner window with "Advanced…" open): measured from
        #: the setting, a small drag there jumped from 3 lines to about 9
        #: (release review r5 of 4.3.18, N-3).
        self._press_shown = LOG_VISIBLE_LINES
        #: Lines dragged so far, up positive.
        self._delta = 0
        #: The size this drag is currently showing, so releasing keeps it.
        self._live = LOG_VISIBLE_LINES

    @classmethod
    def of(cls, log) -> "LogResizeGrip | None":
        """The grip installed on *log*, or None."""
        return getattr(log, cls._INSTALLED, None)

    @property
    def dragging(self) -> bool:
        return self._dragging

    def lines_dragged_to(self) -> int:
        """The lines this log should show for the drag so far: what it
        showed when the drag began, plus the lines dragged. The same delta
        the app-wide setting moves by, so every log moves together."""
        return self._press_shown + self._delta

    @staticmethod
    def _global_y(event) -> int:
        """The pointer's y on the screen, which a resize cannot move."""
        try:
            return int(event.globalPosition().y())
        except AttributeError:             # a synthesised event in a test
            return int(event.position().y())

    def _on_handle(self, pos_y: int) -> bool:
        return 0 <= pos_y <= self.GRAB_BAND

    def eventFilter(self, obj, event) -> bool:      # noqa: N802 (Qt naming)
        try:
            etype = event.type()
            if etype == QEvent.Type.MouseMove:
                if self._dragging:
                    # MEASURED ON THE SCREEN, NOT INSIDE THE WIDGET.
                    #
                    # The panel's top edge moves as it grows, so the same screen
                    # position has a different y inside the log after every
                    # step. Measuring locally fed each resize back into the next
                    # delta and the panel juddered — Basti: *"dragging works but
                    # looks jumpy"*. A global reference cannot move under us.
                    y = self._global_y(event)
                    step = max(1, self._log.fontMetrics().lineSpacing())
                    # Dragging UP (a smaller y) makes the panel taller.
                    delta_lines = int(round((self._press_y - y) / step))
                    self._delta = delta_lines
                    self._live = set_log_visible_lines(
                        self._press_lines + delta_lines, save=False)
                    return True
                self._log.viewport().setCursor(
                    Qt.CursorShape.SizeVerCursor
                    if self._on_handle(int(event.position().y()))
                    else Qt.CursorShape.IBeamCursor)
                return False
            if etype == QEvent.Type.MouseButtonPress:
                if (event.button() == Qt.MouseButton.LeftButton
                        and self._on_handle(int(event.position().y()))):
                    self._dragging = True
                    self._press_y = self._global_y(event)
                    self._press_lines = log_visible_lines()
                    try:
                        self._press_shown = log_lines_shown(self._log)
                    except Exception:      # noqa: BLE001
                        self._press_shown = self._press_lines
                    self._delta = 0
                    self._live = self._press_lines
                    return True
            elif etype == QEvent.Type.MouseButtonRelease and self._dragging:
                self._dragging = False
                # Save the size the DRAG ended on. Reading it back from the
                # setting here is what made a finished drag snap straight back
                # to where it started — the setting still held the old value,
                # because a drag deliberately does not write on every pixel.
                set_log_visible_lines(self._live)
                return True
            elif etype == QEvent.Type.Leave and not self._dragging:
                self._log.viewport().unsetCursor()
        except Exception:      # noqa: BLE001 — a resize must never break a log
            self._dragging = False
        return False


def accent_message_box_button(btn) -> None:
    """Style one message-box button as the app's PRIMARY action button.

    Basti, #164: *"i want the close button to be styled like the generate
    chart button in create chart module (that punchy magenta and white text
    on it)"*.

    It reproduces `QPushButton#primary` as the Create Chart tab paints it
    (``ui/main_window.py`` — the per-tab QSS injector): the tab's own accent
    from ``TAB_COLORS[0]`` (magenta), the same 0.82x hover, and the app's one
    label colour for a filled button (:func:`primary_label`).

    A message-box button cannot simply be given ``objectName("primary")``:
    that QSS is injected into the tab pane, and this button lives in a
    top-level dialog that never sees it.
    """
    from core.settings import AppSettings
    from ui.styles import TAB_COLORS
    from ui.theme import resolve_mode

    btn._cq_tint = TAB_COLORS[0]                # Create Chart's magenta
    btn._cq_tint_qss = _message_box_button_qss
    btn.setStyleSheet(
        _TINT_START + _message_box_button_qss(
            TAB_COLORS[0], resolve_mode(AppSettings().get("appearance", "auto")))
        + _TINT_END)
    # K44: a window with a coloured button keeps it as it is, and gains no
    # second fill on its default (Basti, 2026-09-25).
    from ui.default_button import mark_coloured
    mark_coloured(btn)


def _message_box_button_qss(colour: str, mode: str) -> str:
    """The rules of :func:`accent_message_box_button`, for one appearance."""
    from ui.theme import accent_for
    accent = accent_for(colour, mode)
    hover = primary_hover(accent, mode)
    return (
        f"QPushButton {{ background: {accent}; color: {primary_label(mode)};"
        f" border: 1px solid {accent}; border-radius: 4px;"
        f" padding: 6px 14px; font-weight: 700; }}"
        f"QPushButton:hover {{ background: {hover}; border-color: {hover}; }}"
        f"QPushButton:pressed {{ background: {hover}; }}"
    )


def widen_message_box(box, px: int = 660) -> None:
    """Give a QMessageBox a sensible measure to wrap its text at.

    A QMessageBox sizes itself from its buttons, so a long body is wrapped into
    a tall, narrow column. Basti saw it on the Delete window, 2026-08-28:
    *"it was very high in relation to its width"* — that window had just grown
    several paragraphs (what the run keeps in its "old" folder, the chart copy a
    measurement was taken with, where the files go now) and nothing widened with
    them.

    A full-width spacer row under the text is the standard Qt answer and is
    already used once in `ui/dialogs/settings_dialog.py`; this is that, lifted
    so the delete windows and any future long one share it instead of copying
    it. `px` is a MINIMUM, so a box whose buttons are wider than that is left
    alone.

    Line length matters for reading, not just for looks: much past ~90
    characters the eye loses the start of the next line, and these windows are
    the ones a person must actually read before answering.
    """
    try:
        from PyQt6.QtWidgets import QSizePolicy, QSpacerItem
        grid = box.layout()
        if grid is None:
            return
        grid.addItem(QSpacerItem(int(px), 1, QSizePolicy.Policy.Minimum,
                                 QSizePolicy.Policy.Minimum),
                     grid.rowCount(), 0, 1, grid.columnCount())
    except Exception:      # noqa: BLE001 — a window must still open
        # `_log`, which is what this module binds. `log` is bound nowhere at
        # module level, so the handler that exists to KEEP the window opening
        # raised `NameError` out of itself instead: the caller got a traceback
        # where the comment above promises a window. Every caller today hands
        # in a QMessageBox, whose layout is the QGridLayout `addItem` wants, so
        # nothing reaches it yet; the next caller with a different layout would
        # have, and this handler's whole purpose is the case nobody predicted.
        _log.debug("could not widen the message box", exc_info=True)


def order_message_box_buttons(box, buttons) -> None:
    """Force a QMessageBox's buttons into the left-to-right order given.

    ⚠ USE THIS SPARINGLY, AND ONLY WHEN THE OWNER HAS ASKED FOR THE ORDER.

    Qt normally lays a message box out to the platform's own rule, and on macOS
    that rule puts the confirming action LAST, on the right — the same as
    Finder, Mail and System Settings, and the same as every OK/Cancel window in
    ChromIQ (measured 2026-08-30, not assumed: four windows, all identical).
    Overriding it makes one window disagree with the platform and with its
    siblings, so it needs a reason better than taste.

    The reason it exists: Basti asked for the dark-reference window to read
    "Calibrate now, Skip this step, Cancel" — three buttons of which two are
    ways of going ahead, where reading order matching the order of the steps
    carries more than the platform rule for a plain yes/no pair does.

    `buttons` is the sequence of QAbstractButtons in the order wanted. Anything
    not listed keeps its place after them. Failing is never fatal: a layout
    tweak must not be able to stop a window opening.
    """
    try:
        from PyQt6.QtWidgets import QDialogButtonBox
        bb = box.findChild(QDialogButtonBox)
        if bb is None or bb.layout() is None:
            return
        lay = bb.layout()
        wanted = [b for b in buttons if b is not None]
        for b in wanted:
            lay.removeWidget(b)
        # Drop the stretches Qt inserted for the layout we are replacing;
        # leaving them behind pushes the buttons apart at random.
        for i in reversed(range(lay.count())):
            if lay.itemAt(i).widget() is None:
                lay.takeAt(i)
        for i, b in enumerate(wanted):
            lay.insertWidget(i, b)
        lay.addStretch(1)
    except Exception:      # noqa: BLE001 — never block a window over a layout
        _log.debug("could not reorder the message box buttons", exc_info=True)


class WorkAreaClamped:
    """A window that cannot open with any part of itself off the usable screen.

    Both methods were written for `ui.dialogs.tools_dialogs._ToolDialogBase`
    (B8-72) and lived only there, so every window in the app that is NOT a tool
    dialog was outside the fix. `Ti2RelayoutDialog` is the one that was found:
    it is a plain `QDialog` that opens with a hard-coded ``resize(1280, 820)``
    and never mentions ``availableGeometry`` at all, which is 92 px taller than
    a 1366x768 laptop's work area, with its Apply / Save and Close buttons at
    the very bottom of the right column. So the arithmetic is a mixin, and the
    rule is inherited rather than remembered.

    It is a mixin and not a base class because the classes that need it already
    have one, and because the whole point is that nothing about it depends on
    the window's contents.
    """

    def _work_area_cap(self, fallback: int) -> int:
        """The tallest CLIENT height that still fits the screen's WORK AREA.

        **THIS WAS ``0.9 * availableGeometry().height()``, AND THE MISSING
        TENTH IS NOT SPARE — IT IS THE BOTTOM OF THE RIGHT PANE.** Nine tenths
        of a work area is a round number with nothing behind it, and it is not
        free: measured on the Windows ARM64 VM (B8-39), on a 1032 px work area
        it holds the scanner/camera window **41 px (German) / 25 px (English)
        shorter than its own sizeHint while 75 px of screen sits unused** —
        and those pixels carry *add another scan to average*, *save a
        diagnostic image* and *use fiducial marks*. Re-measured here with the
        Dock shown (work area 994 px): the cap took the window from the 952 px
        it asked for to 894, i.e. 58 px, in exactly the same direction.

        `scanin_dialog.py::MAX_FLOOR_H` already reasons the honest way — the
        screen, minus the taskbar, minus the caption. This is that arithmetic,
        with the caption READ off the window rather than assumed: a window may
        be as tall as the work area can hold it, frame and all, and no taller.

        The chrome reads 0 before the window is mapped, which would let the
        first `resize` ask for a client as tall as the whole work area. That is
        safe because it is not the last word: `_keep_inside_the_work_area`
        runs immediately afterwards and SHRINKS a frame that turns out not to
        fit. Nothing here has to be right first time; it has to be right once
        the frame is real.
        """
        from PyQt6.QtGui import QGuiApplication
        screen = self.screen() or QGuiApplication.primaryScreen()
        if screen is None:
            return fallback
        chrome = max(0, self.frameGeometry().height() - self.height())
        return max(1, screen.availableGeometry().height() - chrome)

    def _keep_inside_the_work_area(self) -> None:
        """Bring the window back inside the screen's WORK AREA after a resize.

        **A DIALOG IS PLACED BEFORE IT IS SIZED, AND NOTHING PUTS IT BACK.**
        ``QDialog::showEvent`` runs ``adjustPosition``, which centres the window
        on its parent and then clamps it against ``availableGeometry`` — with
        the size the window has AT THAT MOMENT. Every dialog in
        ``tools_dialogs.py`` is resized a few lines later, once its rows are
        real and its wrapped labels have claimed their height, so the clamp is
        stale before it matters: the window keeps the top-left corner chosen for
        a shorter window and grows downward, straight under the taskbar.

        Traced on the live window (agent BM, 2026-09-05, German, macOS with the
        Dock shown, work area 994 px):

            base.showEvent on entry     y = -28, h = 744
            base.showEvent on exit      y = 137, h = 860
            just after show()           y = 110, h = 894
            settled                     y = 110, h = 922

        — the height grew by 178 px after the position was chosen. **macOS
        hides this**: Cocoa's ``constrainFrameRect:toScreen:`` shoves the window
        up on every one of those growth steps, which is why the frame lands
        with its bottom exactly on the work area's edge and the defect is
        invisible here. Windows has no such rescue, and the Windows ARM64 VM
        reported this window opening **67 logical px below the usable area,
        hiding three controls completely** — add-a-scan-for-averaging, save a
        diagnostic image, and use the .cht's registration marks (W-07,
        `HANDOVER-to-macos-3.md`). Same code, same arithmetic, one platform
        that catches it and one that does not.

        So the clamp is re-run here, against the work area and not the screen,
        after every resize the window performs. It only ever moves a window
        that is hanging off an edge; one that already fits is left where the
        user put it.

        A window that is NOT ON SCREEN YET is not moved: Qt places it when it
        is shown, inside the work area, but only if nothing has moved it
        before. "Show which presets fit" called this while it was being built
        and opened in the top-left corner of the screen (2026-12-22).
        """
        from PyQt6.QtGui import QGuiApplication
        screen = self.screen() or QGuiApplication.primaryScreen()
        if screen is None:
            return
        work = screen.availableGeometry()
        # `pos()` on a window IS the frame's top-left, and `frameGeometry()`
        # carries the caption and border the work area has to hold as well —
        # clamping the CLIENT rect would leave the title bar off the top.
        frame = self.frameGeometry()
        # A frame TALLER than the work area is brought down to it first, and
        # this is what makes `_work_area_cap` safe before the window is mapped:
        # the cap cannot know the caption's height yet, so it over-asks by
        # exactly the caption, and this takes it back. Never below the window's
        # own minimum — a floor that does not fit the screen is a separate
        # fault and hiding it here would only make it harder to find.
        over = frame.height() - work.height()
        if over > 0 and self.height() - over >= self.minimumHeight():
            self.resize(self.width(), self.height() - over)
            frame = self.frameGeometry()
        x, y = frame.x(), frame.y()
        if x + frame.width() > work.x() + work.width():
            x = work.x() + work.width() - frame.width()
        if y + frame.height() > work.y() + work.height():
            y = work.y() + work.height() - frame.height()
        # …and never off the TOP or LEFT to make the bottom fit: a window taller
        # than the work area cannot be shown whole, and the end with the title
        # bar and the first row on it is the end to keep.
        x, y = max(x, work.x()), max(y, work.y())
        if (x, y) != (frame.x(), frame.y()) and self.isVisible():
            self.move(x, y)


#: The widest a message box may be held open for its own TEXT, as a share of
#: the work area. Wide enough that printtarg's 80-column lines stop wrapping to
#: three, narrow enough that a box is still a box and not a banner across the
#: screen. Only ever a CEILING: a short message is left the width it asked for.
_MESSAGE_BOX_MAX_TEXT_WIDTH = 0.55


def _message_box_height_once_shown(box, label, work) -> int:
    """The height *box* will have once it is shown, its text wrapped.

    **``box.sizeHint()`` IS NOT THAT HEIGHT FOR A PLAIN-TEXT BOX** (4.3.16).
    Until the box is shown its label does not wrap, so each paragraph counts
    as one line: a German warning of long paragraphs measured 749 px here and
    opened 1101 px tall on a 1083 px work area, and was never shortened. Qt
    decides the real size in ``QMessageBoxPrivate::updateSize`` when the box
    is shown: it turns word wrap on once the text is wider than a soft limit
    (half the work area, at most 420 px on macOS and 500 elsewhere), takes the
    layout's minimum width (which holds step 1's spacer) or the window
    title's, never wider than a hard limit, and fixes the height at the
    layout's height for that width. This is that arithmetic, run ahead of
    time with the label's word wrap put back as it was.

    Never smaller than ``sizeHint``, and ``sizeHint`` if anything goes wrong.

    **``sizeHint`` FOR A BOX WITH INFORMATIVE TEXT** (review of 4.3.16): Qt
    sizes those in a branch of ``updateSize`` this does not copy, and the
    estimate came out about twice the real height. ``sizeHint`` is what 4.3.15
    measured them with, so they are measured exactly as there.
    """
    hint = box.sizeHint().height()
    lay = box.layout()
    if label is None or lay is None or box.informativeText():
        return hint
    was = label.wordWrap()
    try:
        width = _message_box_width_once_shown(box, label, lay, work)
        if lay.hasHeightForWidth():
            height = lay.totalHeightForWidth(width)
        else:
            height = lay.totalMinimumSize().height()
        if not box.buttons():
            # A box with no buttons is given "OK" when it is shown
            # (QMessageBox::showEvent), so its button row is not in the
            # layout yet. Its height is a close enough allowance (measured:
            # 6 px over, against 19 px under without it).
            # An empty button: it measures as one line of text, like "OK",
            # and is never shown, so it has no text to translate.
            from PyQt6.QtWidgets import QPushButton
            ok = QPushButton()
            height += ok.sizeHint().height()
            ok.deleteLater()
        return max(hint, height)
    except Exception:      # noqa: BLE001
        return hint
    finally:
        try:
            label.setWordWrap(was)
            lay.activate()
        except Exception:      # noqa: BLE001
            pass


def _message_box_width_once_shown(box, label, lay, work) -> int:
    """The width Qt gives *box* when it is shown (``QMessageBoxPrivate::
    updateSize``), for :func:`_message_box_height_once_shown` and
    :func:`_message_box_text_lines_once_shown`. Leaves the label's word wrap
    as Qt will set it; the caller puts it back."""
    import sys as _sys
    from PyQt6.QtGui import QFontMetrics
    sw = work.width()
    hard = sw if sw <= 1024 else min(sw - 480, 1000)
    soft = min(sw // 2, 420 if _sys.platform == "darwin" else 500)
    label.setWordWrap(False)
    lay.activate()
    width = lay.totalMinimumSize().width()
    if width > soft:
        label.setWordWrap(True)
        lay.activate()
        width = min(max(soft, lay.totalMinimumSize().width()), hard)
    try:
        fm = QFontMetrics(QApplication.font("QMdiSubWindowTitleBar"))
        width = max(width, min(fm.horizontalAdvance(box.windowTitle()) + 50,
                               hard))
    except Exception:      # noqa: BLE001
        pass
    return width


#: The most LINES a message box's text may take, as it is shown, and still be
#: set all in Qt's bold. See step 2b of `keep_message_box_inside_the_work_area`
#: for why five, and what was measured.
_MESSAGE_BOX_BOLD_MAX_LINES = 5


def _message_box_text_lines_once_shown(box, label, work) -> int:
    """How many lines *label*'s text takes once *box* is shown, wrapped at the
    width Qt will give it, in the font it has now. 0 if it cannot be told."""
    lay = box.layout()
    if label is None or lay is None:
        return 0
    was = label.wordWrap()
    try:
        from PyQt6.QtCore import QRect
        from PyQt6.QtGui import QFontMetrics
        width = _message_box_width_once_shown(box, label, lay, work)
        if lay.hasHeightForWidth():
            height = lay.totalHeightForWidth(width)
        else:
            height = lay.totalMinimumSize().height()
        # Lay the box out at that size, as showing it will, and read the
        # label's share of it: the icon, margins and spacing are Qt's. Inside
        # the box's OWN margins (24 px a side on macOS), which the layout's
        # size already counts: without them the label was measured 48 px
        # wider than it opens (936 against 888, on screen), and a text of six
        # lines was counted as five.
        lay.setGeometry(QRect(0, 0, width, height).marginsRemoved(
            box.contentsMargins()))
        text_h = (label.heightForWidth(label.width()) if label.wordWrap()
                  else label.sizeHint().height())
        if text_h <= 0:
            text_h = label.sizeHint().height()
        line = QFontMetrics(label.font()).lineSpacing()
        return max(1, round(text_h / line)) if line > 0 else 0
    except Exception:      # noqa: BLE001
        return 0
    finally:
        try:
            label.setWordWrap(was)
            lay.activate()
        except Exception:      # noqa: BLE001
            pass


def keep_message_box_inside_the_work_area(
        box, *, widen_when_it_fits: bool = True) -> None:
    """A message box may not open taller than the screen it opens on.

    **THE BOX THAT STARTED THIS WAS 1433 px TALL ON A 1079 px WORK AREA, AND
    ITS ONLY BUTTON WAS 372 px BELOW THE BOTTOM OF THE SCREEN.** MEASURED on the
    real screen, in the real app, driving Knut's own journey: Create Chart, CR30,
    Generate, Tools, Edit / create chart patch set. The patch editor put
    printtarg's entire stderr — 51 lines, 3055 characters — into ``setText``,
    and nothing anywhere capped the result.

    **macOS did not rescue it, and could not.** Cocoa's
    ``constrainFrameRect:toScreen:`` normally shoves a grown window back up so
    its bottom lands on the work area's edge; there is no position at which a
    1433 px window fits a 1079 px work area, so it parked the top on the work
    area's top and let 354 px hang off the bottom. Knut's 1920x1080 screen has a
    work area of at most 1055 px, so his overflow was larger than the one
    measured here. His only way out was Esc or Return, which the window said
    nothing about.

    Three things are done about it, in this order, because each changes the
    numbers the next one reads:

    1. **Widen for the TEXT.** ``fit_message_box_buttons`` widens a box to fit
       its BUTTONS and nothing widens it to fit its MESSAGE, so the box took
       420 px while its own ``sizeHint`` asked for 664 — the label got 310 px,
       printtarg's 80-column lines wrapped to two and three each, and the
       message roughly doubled in height. A wider box is a shorter box.
    2. **Move the overflow behind "Show Details".** If it is still too tall, the
       body moves to ``setDetailedText``, which Qt puts in a scroll area of its
       own and which therefore has no height to overflow with. The split is
       MECHANICAL — the first paragraph stays, the whole original goes below —
       so no sentence is invented and nothing is lost.
    3. **Clamp the frame**, while the window is being shown and before anything
       of it is on the screen (until 4.3.134 on the next turn of the event
       loop, and the person saw it jump). Same arithmetic as
       :class:`WorkAreaClamped`, which a ``QMessageBox`` cannot inherit because
       it is Qt's class and not ours.

    ``widen_when_it_fits=False`` makes step 1 apply only to a box that would
    otherwise be too tall for the work area, so a box that fits keeps exactly
    the size Qt gives it. **Every box routed here in 4.3.16 passes it**: until
    then those boxes bypassed this helper, and Basti's rule for that release
    is that a short box looks as it did in 4.3.15 (measured on screen: step 1
    took a one-line question from 420 to 784 px wide, and every other short
    box 5 to 13 px wider). ``warn`` / ``inform`` / ``ask`` and the Print
    tab's questions keep the default, which is what they had in 4.3.15.

    Nothing here can raise: a message box is what the app reaches for when
    something has already gone wrong, and it must not be the thing that fails.
    """
    try:
        from PyQt6.QtCore import Qt, QTimer
        from PyQt6.QtGui import QFontMetrics, QGuiApplication
        from PyQt6.QtWidgets import QLabel, QSizePolicy, QSpacerItem

        screen = box.screen() or QGuiApplication.primaryScreen()
        if screen is None:
            return
        work = screen.availableGeometry()
        lay = box.layout()

        # --- 1. widen for the text ---------------------------------------
        text = box.text() or ""
        label = None
        for child in box.findChildren(QLabel):
            if child.text() == text:
                label = child
                break
        # NOT FOR RICH TEXT (k65, 2026-10-10). Its "lines" are markup: the
        # verification pre-flight's whole body is one line of HTML, so the
        # longest line was the whole message and the box was widened to the
        # cap (998 px measured, against the 768 its own spacer asks for). A
        # rich-text box wraps its paragraphs at the width it was given.
        rich = label is not None and label.textFormat() == Qt.TextFormat.RichText
        wanted = 0

        def _hold_width_open(layout) -> None:
            # setMinimumWidth does NOT work on a QMessageBox — it sizes from
            # its own grid layout and squeezes straight back. A full-width
            # spacer row is the way to hold it open. (Same trick, and same
            # reason, as `fit_message_box_buttons`.)
            layout.addItem(QSpacerItem(wanted, 0,
                                       QSizePolicy.Policy.Minimum,
                                       QSizePolicy.Policy.Expanding),
                           layout.rowCount(), 0, 1, layout.columnCount())
            layout.activate()

        if lay is not None and text and not rich:
            fm = QFontMetrics(label.font() if label is not None else box.font())
            longest = max((fm.horizontalAdvance(ln) for ln in text.splitlines()),
                          default=0)
            # The icon, the margins and the gap between them. Measured off the
            # box rather than guessed: the icon is a pixmap this app sets
            # itself and is not the platform's size.
            chrome = 120
            wanted = min(longest + chrome,
                         int(work.width() * _MESSAGE_BOX_MAX_TEXT_WIDTH))
            if (wanted > 0 and not widen_when_it_fits
                    and _message_box_height_once_shown(box, label, work)
                    <= work.height() - 60):
                wanted = 0          # it fits as Qt sizes it: left as it was
            if wanted > 0:
                _hold_width_open(lay)

        # --- 2. move the overflow behind "Show Details" -------------------
        # The caption is not measurable before the window is mapped, so budget
        # for one. It is taken back in step 3 if it turns out to be wrong.
        #
        # NOT FOR RICH TEXT (2026-10-26). Qt shows the details as PLAIN text,
        # so a rich-text body moved there reads as its own markup, and the
        # verification pre-flight's body is one line of HTML with no paragraph
        # break to cut at: the box kept every word above the fold and gained a
        # "Show Details" button full of <p style=...> tags. Such a box shortens
        # itself (the pre-flight's one-line version) before it calls this.
        #
        # NOT FOR A BOX WITH INFORMATIVE TEXT EITHER (4.3.16, when every box
        # in the app was routed here). Its `text` is the one-line headline and
        # the body is the informative text, so the move had nothing to move:
        # the headline went into "Show Details" and stayed above it as well,
        # the box was no shorter, and the layout Qt builds again for the
        # details dropped whatever a caller had put into the old one (the run
        # picker of the "project already exists" window). Such a box keeps
        # all of its text and is clamped in step 3, as 4.3.15 left it.
        room = work.height() - 60
        if (text and not rich and not box.detailedText()
                and not box.informativeText()
                and _message_box_height_once_shown(box, label, work) > room):
            head = text.split("\n\n", 1)[0]
            if head == text:
                # No paragraph break to cut at (one long wrapped sentence, which
                # is what a translation of a short English message usually is).
                # Keep whole LINES, never a part of one.
                lines = text.splitlines()
                head = "\n".join(lines[:max(1, len(lines) // 4)])
            box.setDetailedText(text)
            box.setText(head)
            # **setDetailedText BUILDS THE BOX A NEW LAYOUT AND DELETES THE OLD
            # ONE** (QMessageBoxPrivate::setupLayout), so `lay` is a dead
            # wrapper here: `lay.activate()` raised "wrapped C/C++ object of
            # type QGridLayout has been deleted" on EVERY box this step
            # shortened, the except below swallowed it, and step 3 was never
            # scheduled. The new layout has also lost step 1's spacer.
            lay = box.layout()
            if lay is not None:
                if wanted > 0:
                    _hold_width_open(lay)
                else:
                    lay.activate()

        # --- 2b. a long text is not set all in bold ------------------------
        # Qt sets a message box's text in BOLD on macOS, all of it, so a
        # warning of forty lines read as one shout (seen on screen, 4.3.15
        # and since). Basti, 2026-10-26: *"some shorter texts might be ok
        # completely bold if it is justified by the importance of the message.
        # but very long text should not be completely bold"*.
        #
        # LONG IS COUNTED IN LINES AS SHOWN, NOT IN "\n" (review of 4.3.16):
        # "Delete this run?\n\nThis cannot be undone." is a short question
        # and must stay as bold as in 4.3.15. The text the box will SHOW,
        # after step 2 (a shortened box's head is a short box like any other),
        # wrapped at the width Qt will give it, in the bold font it has now:
        # up to _MESSAGE_BOX_BOLD_MAX_LINES lines keep Qt's bold untouched,
        # anything longer is set regular. Five because Basti's short boxes
        # are "up to about 4 to 5 lines", and measured on screen, EN and DE,
        # over every literal warn/inform/ask text with a line break: 11 of
        # the 12 take 2 to 5 lines and keep 4.3.15's bold exactly, the one
        # with three paragraphs takes 6 (7 in German). The estimate matched
        # the shown line count on every box opened on screen, 2 to 53 lines.
        #
        # Rich text sets its own weights, and a box with informative text
        # already has a bold title over a regular body: both are left alone.
        if (label is not None and not rich and not box.informativeText()
                and box.text() and label.font().bold()
                and _message_box_text_lines_once_shown(box, label, work)
                > _MESSAGE_BOX_BOLD_MAX_LINES):
            regular = label.font()
            regular.setBold(False)
            label.setFont(regular)
            # …AND A STYLE SHEET RULE, because the font alone does not last:
            # on macOS QMessageBox::changeEvent sets the label bold again on
            # every FontChange, and the app's style sheet gives the box one
            # when it is polished (measured on screen: bold again once shown).
            # A style sheet's weight wins over setFont.
            label.setStyleSheet(
                (label.styleSheet() + " " if label.styleSheet() else "")
                + "QLabel { font-weight: 400; }")

        # --- 3. clamp and place it, before it is seen ---------------------
        # In the box's own Show event: its text is wrapped and its size is
        # final, and nothing is on the screen yet, so nobody sees it move
        # (`ui.window_place`; until 4.3.134 one turn later, and it jumped).
        def _clamp() -> None:
            try:
                sc = box.screen() or QGuiApplication.primaryScreen()
                if sc is None:
                    return
                w = sc.availableGeometry()
                frame = box.frameGeometry()
                over = frame.height() - w.height()
                if over > 0:
                    box.resize(box.width(), max(1, box.height() - over))
                    frame = box.frameGeometry()
                x, y = frame.x(), frame.y()
                if x + frame.width() > w.x() + w.width():
                    x = w.x() + w.width() - frame.width()
                if y + frame.height() > w.y() + w.height():
                    y = w.y() + w.height() - frame.height()
                # Never off the top or left to make the bottom fit: the end with
                # the title bar and the first line of the message on it is the
                # end to keep.
                x, y = max(x, w.x()), max(y, w.y())
                if (x, y) != (frame.x(), frame.y()):
                    box.move(x, y)
                # …and over the window it belongs to: Qt chose the place for
                # the size the box had before its text was wrapped, and puts
                # a box without a parent in the middle of the SCREEN.
                from ui.window_place import open_centred
                if box.isVisible():
                    open_centred(box)
            except Exception:      # noqa: BLE001
                pass

        from ui.window_place import (before_it_is_seen, check_the_edge,
                                     is_opening)
        if is_opening(box):
            _clamp()                            # nobody sees it yet
        elif box.isVisible():
            QTimer.singleShot(0, _clamp)        # an open box got a new text
        else:
            before_it_is_seen(box, _clamp)
            before_it_is_seen(box, lambda: check_the_edge(box))
    except Exception:      # noqa: BLE001 — a warning must never be what raises
        _log.debug("could not fit the message box to the work area",
                   exc_info=True)


def fit_message_box_buttons(box, stack_when_too_wide: bool = False) -> None:
    """Fit **every** button of a QMessageBox to the label it will paint.

    Knut, #130 2026-07-28, on the Delete windows: *"The button Delete Run 4
    Permanently has its text cut on both sides. Again, all windows created must
    follow the universal rules created to prevent this happening."*

    A button added with ``QMessageBox.addButton`` sizes itself from the font it
    has at that moment; :class:`ButtonFontFilter` then swaps it to Menlo in
    capitals, which is wider, and the label is clipped at both ends. The filter
    re-fits at polish — but **polish does not happen offscreen**, which is
    exactly why a window can look right in a rendered check and clip in the real
    application. Calling this when the window is built removes the dependency on
    when polish happens.

    Use it for every message box that carries a button whose label is longer
    than a word or two.

    It applies :meth:`ButtonFontFilter.fit`, **not** :func:`fit_button_width`:
    the former puts the final font on the button *first* and then measures it.
    Measuring before the swap is the whole bug — it computes a width for the
    narrow font and the wide one is painted into it.
    """
    try:
        buttons = list(box.buttons())
        for btn in buttons:
            ButtonFontFilter.fit(btn)
        stacked = bool(stack_when_too_wide) and _stack_buttons_when_too_wide(box, buttons)
        # WIDEN THE BOX, NOT JUST THE BUTTONS.
        #
        # Fitting each button sets its minimum width, but a QMessageBox sizes
        # itself from its TEXT — so a row of buttons wider than the message is
        # simply squeezed back below the minimum, and the labels clip again.
        # With two short buttons the text is usually wider anyway and it never
        # showed; three long ones (Basti, 2026-08-08: "JSE AS BASE FOR A NEW
        # PROFILE", the U shaved off) made it obvious.
        lay = box.layout()
        if buttons and lay is not None:
            needed = sum(b.sizeHint().width() for b in buttons)
            needed += 12 * (len(buttons) + 1)      # spacing plus the margins
            if stacked:     # one above the other: the widest one decides
                needed = max(b.sizeHint().width() for b in buttons) + 24
            # ON macOS THE BUTTON ROW DOES NOT GET THE ICON'S COLUMN. Qt puts
            # a QMessageBox's buttons under the text only (column 1), while
            # the spacer below spans every column, so the icon's width was
            # counted as room the buttons could use. Final review of 4.3.5
            # beta 2, measured on screen: M-PRINT-PS-ASK's middle button was
            # given 297 px for a 297 px label (no padding, the letters on its
            # border) in a box 879 px wide. The same allowance as
            # `spread_message_box_buttons`.
            import sys as _sys
            if _sys.platform == "darwin":
                icon_w = 0
                for lbl in box.findChildren(QLabel):
                    pm = lbl.pixmap()
                    if pm is not None and not pm.isNull():
                        icon_w = max(icon_w, lbl.sizeHint().width() + 20)
                needed += icon_w
            # setMinimumWidth does NOT work on a QMessageBox — it sizes from its
            # own grid layout and squeezes straight back. A full-width spacer row
            # is the way to hold it open.
            from PyQt6.QtWidgets import QSizePolicy, QSpacerItem
            lay.addItem(QSpacerItem(needed, 0,
                                    QSizePolicy.Policy.Minimum,
                                    QSizePolicy.Policy.Expanding),
                        lay.rowCount(), 0, 1, lay.columnCount())
        if lay is not None:
            lay.activate()     # let the box re-measure itself around them
    except Exception:      # noqa: BLE001 — sizing must never raise
        pass



# ---- message boxes with long buttons: one row, else even rows ------------
#
# The 4.3.39 integration (the owner: two German buttons overlapped; the
# combined review: Cancel below the edge of a 1280 x 800 laptop when stacked
# one per row). ONE rule for any message box whose buttons may not fit side
# by side: `arrange_message_box_buttons`. Callers so far: the loader's choice
# windows (`ui.ti2_loader._choice_box`) and the Guided question
# M-GUIDED-SET-PAGES (`ui.tabs.tab_chart`).

#: Space between the buttons of a wrapped row, in both directions, and the
#: least space side by side where that saves a row.
LONG_BUTTON_GAP = 12
LONG_BUTTON_LEAST_GAP = 8


def long_buttons_work_area(box):
    """The work area a message box with long buttons must fit (a test or a
    driver may stand in a smaller screen here)."""
    from PyQt6.QtGui import QGuiApplication
    screen = box.screen() or QGuiApplication.primaryScreen()
    return screen.availableGeometry() if screen is not None else None


def long_buttons_width_limit(box) -> int:
    """The widest the box may be: Qt's own message-box limit
    (`_message_box_width_limit`), and the same rule applied to
    :func:`long_buttons_work_area`, whichever is smaller."""
    limit = _message_box_width_limit(box)
    work = long_buttons_work_area(box)
    if work is not None:
        w = work.width()
        limit = min(limit, w if w <= 1024 else min(w - 480, 1000))
    return limit


def _long_buttons_room(box) -> int:
    """The width the buttons have: the box's limit less its margins, and on
    macOS less the icon's column, as Qt puts a message box's buttons under
    its text only (measured on screen, the Guided question: the row starts
    86 px in, after its question-mark icon; the same allowance as
    `_stack_buttons_when_too_wide`). The 14 px between the two columns are
    there without an icon as well: they were left out, so the last button of a
    row in "Some of these colours are too close" ran out of the German window
    (4.3.142)."""
    import sys as _sys
    m = box.contentsMargins()
    lay = box.layout()
    lm = lay.contentsMargins() if lay is not None else m
    room = (long_buttons_width_limit(box) - m.left() - m.right()
            - lm.left() - lm.right())
    if _sys.platform == "darwin":
        icon_w = 14
        for lbl in box.findChildren(QLabel):
            pm = lbl.pixmap()
            if pm is not None and not pm.isNull():
                icon_w = max(icon_w, lbl.sizeHint().width() + 14)
        room -= icon_w
    return room


def _button_need(btn) -> int:
    return max(btn.sizeHint().width(), btn.minimumWidth())


class _ReturnPresses(QObject):
    """Return / Enter on the box presses *button* (the wrapped layout's
    shown default): Qt clears a default flag set before the box is shown,
    so the flag alone does not hold (round-2 review of 4.3.39, MINOR-1)."""

    def __init__(self, box, button):
        super().__init__(box)
        self._button = weakref.ref(button)

    def eventFilter(self, obj, event):  # noqa: N802 — Qt's name
        if (event.type() == QEvent.Type.KeyPress
                and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                and not event.modifiers()):
            btn = self._button()
            if btn is not None and btn.isVisible() and btn.isEnabled():
                btn.click()
                return True
        return False


def arrange_message_box_buttons(box, ordered, default) -> int:
    """Lay out a message box's buttons so none overlaps or is cut, on any
    screen; returns the number of rows. Call it after
    `keep_message_box_inside_the_work_area`, instead of
    `fit_message_box_buttons`. *ordered*: the box's buttons in the order
    they are to be read (the way out last); *default*: the button Return
    presses (also the box's default and, if the caller set it, Escape).

    * ONE ROW when they fit side by side in the widest the box may be
      (measured with the button box's own spacing): exactly
      `fit_message_box_buttons`, Qt's own row.
    * Otherwise AS FEW ROWS AS FIT, side by side in each row, all of one
      width, left-aligned with the text, in *ordered*'s order. Qt's own
      buttons stay in the box, hidden, and each shown button presses its
      twin, so the box still reports the button pressed and Escape still
      presses the box's escape button. Return presses *default*'s twin.
      The box keeps the widest width it may have, so its text stays short.
    * A paragraph's space above the buttons in both cases.
    * Only when the box is still taller than the work area does its
      informative text go into a scroll area just tall enough that every
      button stays on screen."""
    from PyQt6.QtWidgets import (QDialogButtonBox, QGridLayout, QSizePolicy,
                                 QSpacerItem)
    rows = 1
    try:
        for b in ordered:
            ButtonFontFilter.fit(b)
        bb = box.findChild(QDialogButtonBox)
        bl = bb.layout() if bb is not None else None
        gap = bl.spacing() if bl is not None and bl.spacing() >= 0 else 6
        need = sum(_button_need(b) for b in ordered) + gap * (len(ordered) - 1)
        lay = box.layout()
        if need <= _long_buttons_room(box) or lay is None or bb is None:
            fit_message_box_buttons(box)
        else:
            room = _long_buttons_room(box)
            shown = []
            for real in ordered:
                twin = QPushButton(real.text(), box)
                ButtonFontFilter.fit(twin)
                twin.clicked.connect(real.click)
                twin.setAutoDefault(False)
                shown.append(twin)
            width = max(_button_need(b) for b in shown)
            per_row = max(1, min(len(shown), (room + LONG_BUTTON_LEAST_GAP)
                                 // (width + LONG_BUTTON_LEAST_GAP)))
            gap = LONG_BUTTON_GAP
            if per_row > 1:
                gap = min(gap, (room - per_row * width) // (per_row - 1))
            holder = QWidget(box)
            holder.setObjectName("long_buttons")
            grid = QGridLayout(holder)
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setHorizontalSpacing(gap)
            grid.setVerticalSpacing(LONG_BUTTON_GAP)
            # ONE WIDTH FOR ALL: the columns carry it and the buttons fill
            # their column (the button-font filter re-fits a button's own
            # minimum width when it is polished, so a width set on the button
            # would not hold)
            for i, twin in enumerate(shown):
                twin.setParent(holder)
                twin.setSizePolicy(QSizePolicy.Policy.Expanding,
                                   QSizePolicy.Policy.Fixed)
                grid.addWidget(twin, i // per_row, i % per_row)
            for col in range(per_row):
                grid.setColumnMinimumWidth(col, width)
            grid.setColumnStretch(per_row, 1)
            twin_default = shown[ordered.index(default)] \
                if default in ordered else shown[-1]
            twin_default.setDefault(True)
            box._return_presses = _ReturnPresses(box, twin_default)
            box.installEventFilter(box._return_presses)
            bb.hide()
            r, c, rs, cs = lay.getItemPosition(lay.indexOf(bb))
            lay.addWidget(holder, r, c, rs, cs)
            lay.addItem(QSpacerItem(room, 0, QSizePolicy.Policy.Minimum,
                                    QSizePolicy.Policy.Expanding),
                        lay.rowCount(), 0, 1, lay.columnCount())
            lay.activate()
            rows = -(-len(shown) // per_row)
        _space_above_buttons(box)
        _scroll_text_when_too_tall(box)
    except Exception:      # noqa: BLE001 — sizing must never raise
        _log.debug("could not arrange the message box's buttons", exc_info=True)
    return rows


def _space_above_buttons(box) -> None:
    """One blank line of the text (the gap between two of its paragraphs)
    between the text and the buttons, one row or several (the owner,
    4.3.39: the first button sat too close to the text)."""
    from PyQt6.QtWidgets import QDialogButtonBox
    label = box.findChild(QLabel, "qt_msgbox_informativelabel")
    gap = (label or box).fontMetrics().lineSpacing()
    target = box.findChild(QWidget, "long_buttons") or box.findChild(
        QDialogButtonBox)
    if target is not None:
        m = target.contentsMargins()
        target.setContentsMargins(m.left(), gap, m.right(), m.bottom())


def _scroll_text_when_too_tall(box) -> None:
    """Only when the box, buttons in rows, is still taller than the work
    area: its informative text goes into a scroll area just tall enough that
    the whole box, and so every button, stays on screen."""
    from PyQt6.QtWidgets import QFrame, QScrollArea
    work = long_buttons_work_area(box)
    lay = box.layout()
    label = box.findChild(QLabel, "qt_msgbox_informativelabel")
    if work is None or lay is None or label is None:
        return
    lay.activate()
    width = max(box.sizeHint().width(), long_buttons_width_limit(box))
    height = (lay.totalHeightForWidth(width)
              if lay.hasHeightForWidth() else box.sizeHint().height())
    over = height - (work.height() - 60)       # the caption and a margin
    if over <= 0:
        return
    text_h = label.heightForWidth(max(100, _long_buttons_room(box)))
    if text_h <= 0:
        text_h = label.sizeHint().height()
    r, c, rs, cs = lay.getItemPosition(lay.indexOf(label))
    area = QScrollArea(box)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setWidgetResizable(True)
    area.setObjectName("long_buttons_text_scroll")
    lay.removeWidget(label)
    area.setWidget(label)
    area.setFixedHeight(max(120, text_h - over))
    lay.addWidget(area, r, c, rs, cs)
    lay.activate()


def _message_box_width_limit(box) -> int:
    """The widest Qt lets a QMessageBox be (``QMessageBoxPrivate::updateSize``):
    the work area's width less 480, at most 1000, and the whole width on a work
    area of 1024 or less."""
    from PyQt6.QtGui import QGuiApplication
    screen = box.screen() or QGuiApplication.primaryScreen()
    if screen is None:
        return 1000
    w = screen.availableGeometry().width()
    return w if w <= 1024 else min(w - 480, 1000)


def _stack_buttons_when_too_wide(box, buttons) -> bool:
    """Put a message box's buttons one above the other when side by side they
    cannot fit the widest box Qt allows (``_message_box_width_limit``).

    Final review of 4.3.5 beta 2, measured on screen: M-PRINT-PS-ASK's two
    approved choices as buttons need about 1100 px side by side in German and
    Spanish, Qt holds the box at 1000 (800 on a 1280-wide screen), and the row
    was squeezed until the first button's label ran under the second. Stacked,
    each button keeps its whole label, as the "Print like" row on the tab
    does. Returns True when it stacked them.

    THE ROW IS MEASURED, NOT ESTIMATED (regression review of beta 2): the
    first version allowed 12 px a gap, the icon plus 20 and 48 of margins,
    about 40 px more than the box really uses, so in English on any screen
    wider than 1480 (Qt's 1000 px) the choices were stacked although side by
    side they fit with their full padding (measured on screen: the row 870,
    the box 980). Now: the buttons and the button box's own spacing, the
    box's margins, and on macOS the icon's column with Qt's 14 px indent
    (``QMessageBoxPrivate::setupLayout``, where the buttons sit under the
    text only)."""
    try:
        import sys as _sys
        from PyQt6.QtWidgets import QDialogButtonBox
        bb = box.findChild(QDialogButtonBox)
        if bb is None or not buttons:
            return False
        bl = bb.layout()
        gap = bl.spacing() if bl is not None and bl.spacing() >= 0 else 6
        needed = (sum(max(b.sizeHint().width(), b.minimumWidth()) for b in buttons)
                  + gap * (len(buttons) - 1))
        m = box.contentsMargins()
        needed += m.left() + m.right()
        lay = box.layout()
        if lay is not None:
            lm = lay.contentsMargins()
            needed += lm.left() + lm.right()
        if _sys.platform == "darwin":
            icon_w = 0
            for lbl in box.findChildren(QLabel):
                pm = lbl.pixmap()
                if pm is not None and not pm.isNull():
                    icon_w = max(icon_w, lbl.sizeHint().width() + 14)
            needed += icon_w
        if needed <= _message_box_width_limit(box):
            return False
        bb.setOrientation(Qt.Orientation.Vertical)
        _log.debug("message box buttons stacked: %d px needed side by side", needed)
        return True
    except Exception:      # noqa: BLE001 — sizing must never raise
        return False


def widen_dialog_to_fit_the_work_area(dlg, max_share: float = 0.9) -> None:
    """Make a dialog of wrapped text WIDER until it is no taller than the
    work area (a wider window is a shorter one), never past *max_share* of
    the work area's width.

    Final review of 4.3.5 beta 2, measured on screen with the work area of a
    1280x800 screen with the Dock shown (705 pt): the ColorMunki's Calibration
    Complete windows for a manual re-measurement and for a guided refinement,
    with the approved M-CAL-DONE-UNDERLAY paragraph under the instrument's
    steps, were 750 (English) to 814 (German) pt tall, so their OK button was
    under the Dock. Done once the window is SHOWN: before that its fonts are
    not final and its layout under-reported its height by up to 40 pt
    (measured). Nothing happens to a window that already fits."""
    from functools import partial
    from PyQt6.QtCore import QTimer
    QTimer.singleShot(0, partial(_widen_now, dlg, max_share))


def _widen_now(dlg, max_share: float) -> None:
    try:
        from PyQt6.QtGui import QGuiApplication
        if not dlg.isVisible():
            return
        lay = dlg.layout()
        if lay is None or not lay.hasHeightForWidth():
            return
        screen = dlg.screen() or QGuiApplication.primaryScreen()
        if screen is None:
            return
        work = screen.availableGeometry()
        frame = dlg.frameGeometry()
        chrome = max(0, frame.height() - dlg.height())
        room = work.height() - chrome
        if frame.height() <= work.height():
            return
        w = dlg.width()
        cap = max(w, int(work.width() * max_share))
        while w < cap and lay.totalHeightForWidth(w) > room:
            w = min(cap, w + 20)
        h = min(room, lay.totalHeightForWidth(w))
        dlg.setMinimumSize(w, h)
        dlg.resize(w, h)
        from ui.window_place import centre_now
        centre_now(dlg)        # it has just opened; wider now, so centred anew
    except Exception:      # noqa: BLE001 — sizing must never raise
        _log.debug("could not widen the dialog to the work area", exc_info=True)


def spread_message_box_buttons(box, order=None) -> None:
    """Share the width of a message box evenly between its buttons.

    Qt right-aligns a `QDialogButtonBox`, which reads fine for two buttons and
    badly for four: they bunch into the right-hand half with a wide empty gap
    beside them (Basti, 2026-08-27, on the "project already exists" window).
    This lets every button grow to an equal share of the row, so a four-button
    window reads as four choices rather than one plus three afterthoughts.

    Call it AFTER :func:`fit_message_box_buttons`, which is what makes the box
    wide enough for the labels in the first place; this only decides how the
    width that already exists is divided.

    *order*, when given, is the buttons in the left-to-right order they should
    appear. Qt lays a `QDialogButtonBox` out by ROLE, and on macOS that put
    Cancel second — between the two safe answers and the destructive one, which
    is the worst place for it (Basti: *"i want cancel on the very right"*). It
    is ignored unless it is exactly the box's own buttons: an order missing one
    silently sent that button to the front, and an order naming a widget the box
    does not own re-parented it INTO the box.

    NOTHING IS TOUCHED UNLESS THE RESULT WILL FIT. Equal shares need room for
    the WIDEST label, not the mean one, and long labels in a long language can
    ask for more than the screen has. The first version measured that too late —
    it had already removed Qt's stretches — so on a narrow screen it left the row
    worse than it found it: measured with the Dutch labels, 0 clipped without the
    call and 2 clipped with it.
    """
    try:
        from PyQt6.QtWidgets import (QApplication, QDialogButtonBox, QLabel,
                                     QSizePolicy, QSpacerItem)

        buttons = list(box.buttons())
        # A ROW OF TWO IS NOT A BUNCH. Qt's right-aligned pair reads correctly
        # and is what every other window in the app shows.
        bb = box.findChild(QDialogButtonBox)
        outer = box.layout()
        if bb is None or bb.layout() is None or outer is None:
            return
        if order is not None and set(order) != set(buttons):
            _log.warning("spread: the given button order is not this box's "
                         "buttons — ignoring it")
            order = None

        # ORDER FIRST, AND FOR ANY NUMBER OF BUTTONS.
        #
        # This function does two jobs — it puts the buttons in the order the
        # caller asked for, and it shares the row's width between them — and a
        # single `len(buttons) < 3` return used to skip BOTH. Sharing the width
        # of a two-button row is pointless, which is what that guard was for;
        # but the ORDER matters at any count, and Qt lays a QDialogButtonBox out
        # by ROLE, which on macOS puts Cancel on the LEFT. So every two-button
        # window in ChromIQ ignored the order it was given and put Cancel where
        # Basti has twice asked it not to be: *"cancel should always be on the
        # very right"*.
        if order:
            lay = bb.layout()
            for b in order:
                lay.removeWidget(b)
            for b in order:
                lay.addWidget(b)
        if len(buttons) < 3:
            return          # ordered, but a two-button row needs no spreading

        widest = max(b.sizeHint().width() for b in buttons)
        # The icon has its own grid column and the button row does not get it,
        # so a box with an icon is that much narrower across the buttons.
        icon_w = 0
        for lbl in box.findChildren(QLabel):
            pm = lbl.pixmap()
            if pm is not None and not pm.isNull():
                icon_w = max(icon_w, lbl.sizeHint().width() + 20)
        needed = len(buttons) * (widest + 18) + 24 + icon_w
        screen = QApplication.primaryScreen()
        if screen is not None and needed > screen.availableGeometry().width() - 80:
            _log.debug("spread: %d px needed, screen too narrow — left as Qt "
                       "drew it", needed)
            return

        lay = bb.layout()
        # The stretches Qt inserts to push the row to one side.
        for i in reversed(range(lay.count())):
            item = lay.itemAt(i)
            if item is not None and item.widget() is None:
                lay.takeAt(i)
        if order:
            for b in order:
                lay.removeWidget(b)
            for b in order:
                lay.addWidget(b)
        for i in range(lay.count()):
            item = lay.itemAt(i)
            w = item.widget() if item is not None else None
            if w is not None:
                w.setSizePolicy(QSizePolicy.Policy.Expanding,
                                w.sizePolicy().verticalPolicy())
                lay.setStretch(i, 1)
        outer.addItem(QSpacerItem(needed, 0,
                                  QSizePolicy.Policy.Minimum,
                                  QSizePolicy.Policy.Expanding),
                      outer.rowCount(), 0, 1, outer.columnCount())
        outer.activate()
        lay.activate()
    except Exception:      # noqa: BLE001 — sizing must never raise
        pass


class NameOrderProxy(QSortFilterProxyModel):
    """Sorts a `QFileSystemModel` the way ChromIQ orders names EVERYWHERE.

    Ordering only — subclasses add filtering. Installed on all four file-dialog
    helpers unconditionally, because the whole point is that a person cannot
    tell which dialog they are in from the order the names come out in.

    IT USED TO DEPEND ON THE CALLER'S FILTER STRING. The proxy was installed
    only `if exts:`, so a dialog opened with `"ChromIQ profile (project.json)"`
    — no `*.` glob — got a different order from one opened with
    `"TI3 files (*.ti3)"`, and `ui/parameter_widget.py` took its filter from
    `data/parameters.yaml`, which meant a *YAML file* decided how a list of
    names was sorted. That is why the rule lives in `core.name_order` and the
    install is unconditional (Basti, 2026-09-02).
    """

    #: Group directories above files. Qt does this on Windows and Linux and
    #: deliberately does NOT on macOS (`QFileSystemModelSorter` guards the
    #: branch with `#ifndef Q_OS_MAC`), so ChromIQ's three platforms disagreed
    #: with each other. We group everywhere: in a picker over `~/ChromIQ/` the
    #: folders ARE the projects, and grouping them makes the list scannable.
    folders_first = True

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        # These govern only the base-class fallback below (a non-name column,
        # or the exception path). The name column goes through
        # `core.name_order`. Set anyway so that NO path can fall back to the
        # ASCII order this class exists to remove — Qt's defaults here are
        # `CaseSensitive` and locale-unaware, measured.
        self.setSortCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.setSortLocaleAware(True)

    def lessThan(self, left: QModelIndex, right: QModelIndex) -> bool:
        if self.sortColumn() != 0:          # Size / Kind / Date — Qt's business
            return super().lessThan(left, right)
        src = self.sourceModel()
        try:
            l_dir, r_dir = src.isDir(left), src.isDir(right)
            if self.folders_first and l_dir != r_dir:
                return l_dir
            l_name, r_name = src.fileName(left), src.fileName(right)
        except Exception:      # noqa: BLE001 — never break a file dialog
            return super().lessThan(left, right)
        return name_sort_key(l_name) < name_sort_key(r_name)


class _ExtensionFilterProxy(NameOrderProxy):
    """Hides files whose extension is not in the allowed set; directories are
    always shown. An empty set filters nothing, so this is also the plain
    "order it properly" proxy for a dialog with no extensions to match on."""

    def __init__(self, extensions: list[str], parent=None) -> None:
        super().__init__(parent)
        self._exts = {e.lower() for e in extensions}

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex) -> bool:
        if not self._exts:
            return True
        src = self.sourceModel()
        idx = src.index(source_row, 0, source_parent)
        try:
            if src.isDir(idx):
                return True
            name = src.fileName(idx)
        except Exception:
            return True
        dot = name.rfind(".")
        if dot < 0:
            return False
        return ("." + name[dot + 1:].lower()) in self._exts


def _parse_extensions(name_filter: str) -> list[str]:
    """Return ['.ti3', '.icc'] from 'ICC profiles (*.icc *.icm)'."""
    return ["." + e.lower() for e in re.findall(r"\*\.(\w+)", name_filter)]


def _input_bg_qss() -> str:
    """Per-widget QSS rule forcing the body of QComboBox / QSpinBox /
    QDoubleSpinBox to the current theme's input background colour
    (white in light, BG_INPUT #1f1f1f in dark). App-wide QSS for these
    rules is silently ignored by Qt's QStyleSheetStyle for compound
    widgets, but per-widget setStyleSheet bypasses that quirk."""
    bg = QApplication.palette().base().color().name()
    return (
        "QComboBox:enabled, QSpinBox:enabled, QDoubleSpinBox:enabled {"
        f" background-color: {bg};"
        "}"
    )


def confirm(
    parent,
    title: str,
    text: str,
    buttons: QMessageBox.StandardButton,
    default: "QMessageBox.StandardButton | None" = None,
    destructive: "QMessageBox.StandardButton | None" = None,
) -> QMessageBox.StandardButton:
    """Yes/No-style confirmation prompt without the question-mark icon.

    A drop-in for ``QMessageBox.question`` (which bakes in the “?” icon the
    user dislikes): same signature shape, returns the StandardButton clicked.
    ``destructive`` names the button that destroys or replaces something: it
    is never drawn filled (K44), whether or not it is the default.
    """
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    box.setIcon(QMessageBox.Icon.NoIcon)
    box.setStandardButtons(buttons)
    if default is not None:
        box.setDefaultButton(default)
    if destructive is not None and box.button(destructive) is not None:
        from ui.default_button import mark_destructive
        mark_destructive(box.button(destructive))
    keep_message_box_inside_the_work_area(box, widen_when_it_fits=False)
    fit_message_box_buttons(box)
    box.exec()
    return box.standardButton(box.clickedButton())


def message_box(icon, parent, title: str, text: str,
                buttons: "QMessageBox.StandardButton | None" = None,
                default: "QMessageBox.StandardButton | None" = None
                ) -> QMessageBox.StandardButton:
    """``QMessageBox.critical`` (``warning``, ``information``, ``question``)
    as an instance, so it goes through
    :func:`keep_message_box_inside_the_work_area` like every other box (4.3.16).

    Built exactly as Qt's static builds it (``QMessageBox::showNewMessageBox``):
    the same icon, title, text and parent; the standard buttons added in
    Qt's order; as the default, *default* if given, otherwise the first button
    with the accept role; Escape left to Qt, which detects it when the box is
    shown. Returns what the static returns: the standard button clicked, and
    ``Cancel`` when ``exec`` returns -1. The box is deleted afterwards
    (``deleteLater``), as the static's is.
    """
    sb = QMessageBox.StandardButton
    if buttons is None:
        buttons = sb.Ok
    if default is None:
        default = sb.NoButton
    box = QMessageBox(icon, title, text, sb.NoButton, parent)
    from PyQt6.QtWidgets import QDialogButtonBox
    bbox = box.findChild(QDialogButtonBox)
    mask = sb.FirstButton.value
    while mask <= sb.LastButton.value:
        button = sb(mask)
        mask <<= 1
        if not (buttons & button):
            continue
        pushed = box.addButton(button)
        if box.defaultButton() is not None:
            continue
        if ((default == sb.NoButton and bbox is not None
             and bbox.buttonRole(pushed) == QDialogButtonBox.ButtonRole.AcceptRole)
                or (default != sb.NoButton and button == default)):
            box.setDefaultButton(pushed)
    keep_message_box_inside_the_work_area(box, widen_when_it_fits=False)
    try:
        if box.exec() == -1:
            return sb.Cancel
        return box.standardButton(box.clickedButton())
    finally:
        # Qt's static deletes its box on return; this one would stay a hidden
        # child of *parent*. The answer is read above, before it goes.
        box.deleteLater()


def lowest_height(layout, width: int) -> int:
    """The lowest height at which *layout* squeezes no row, *width* px wide.

    A layout's `minimumSize` does not ask a wrapped label how high it is at
    that width, so a window held to it can be made too low for its texts
    (4.3.131)."""
    floor = layout.minimumSize().height()
    if layout.hasHeightForWidth():
        floor = max(floor, layout.minimumHeightForWidth(width))
    return floor


class NoScrollComboBox(QComboBox):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setStyleSheet(_input_bg_qss())

    def wheelEvent(self, event):
        if self.hasFocus():
            super().wheelEvent(event)
        else:
            event.ignore()

    def showPopup(self) -> None:  # noqa: N802 (Qt override)
        grey_disabled_items(self)
        super().showPopup()


#: The data role a greyed entry's colour is written under by
#: :func:`grey_disabled_items`, so it is taken off again when the entry is
#: enabled and never touches a colour somebody else set.
_GREYED_MARK_ROLE = int(Qt.ItemDataRole.UserRole) + 0x6E7


def grey_disabled_items(combo) -> None:
    """Give every DISABLED entry of *combo*'s list the palette's disabled
    text colour, and take it off an entry that is enabled again.

    Knut, 2026-12-04 (point 3, on 4.3.90): the i1iO's greyed "Left" and
    "Right" under the clip border's Side were still drawn in full black. The
    4.3.89 style-sheet rule (``QComboBox::item:disabled``) does not reach a
    combo that carries its own style sheet, which every NoScrollComboBox does
    (`_input_bg_qss`); measured on screen. The colour is written into the
    entry itself, which every delegate honours."""
    from PyQt6.QtGui import QBrush, QPalette
    model = combo.model()
    if model is None:
        return
    grey = combo.palette().color(QPalette.ColorGroup.Disabled,
                                 QPalette.ColorRole.Text)
    for row in range(model.rowCount()):
        idx = model.index(row, combo.modelColumn())
        if not idx.isValid():
            continue
        enabled = bool(model.flags(idx) & Qt.ItemFlag.ItemIsEnabled)
        ours = bool(model.data(idx, _GREYED_MARK_ROLE))
        if not enabled and not ours:
            model.setData(idx, QBrush(grey), Qt.ItemDataRole.ForegroundRole)
            model.setData(idx, True, _GREYED_MARK_ROLE)
        elif enabled and ours:
            model.setData(idx, None, Qt.ItemDataRole.ForegroundRole)
            model.setData(idx, False, _GREYED_MARK_ROLE)


class ElidingComboBox(NoScrollComboBox):
    """A combo whose MINIMUM width is a few characters, not its longest item.

    THE VISIBLE TRADE IS ACCEPTED — DO NOT "FIX" IT. Basti, 2026-08-27, having
    been shown exactly what it costs: ONE option in ONE language is trimmed. The
    Create-layout dropdown's longer Russian option needs 325 px in a 304 px box,
    so it reads "…затем вписать в стр…". The full string is still in the open
    dropdown and in the tooltip; only the collapsed box trims. Portuguese sits
    4 px inside the limit and may trim on some displays — same sentence, same
    ending. German has 25 px of room and English 113.

    He was offered three ways out — accept it, shorten the two long strings, or
    give that row the panel's full width the way the text-distance row has — and
    chose to accept. So a later reader finding a "…" here is looking at a
    decision, not a defect, and shortening those strings or widening that row
    would be undoing it.

    ``QComboBox`` computes both ``sizeHint()`` **and** ``minimumSizeHint()``
    over every row in its model (``QComboBoxPrivate::recomputeSizeHint``, for
    every size-adjust policy except ``AdjustToMinimumContentsLengthWithIcon``).
    So a combo that offers a sentence — "Prioritise chart area, then fit
    patches to it" — turns that sentence into a hard floor for the grid column
    it sits in, and through it for the whole panel. The Create Chart pane is
    locked at 580 px to line up with Print, Measure and Check & Refine, so the
    floor has nowhere to go: the panel scrolls sideways instead.

    Measured on screen, 2026-08-27, Create Chart > Manual with every section
    open: English needs 494 px into a 540 px viewport and is fine, which is why
    the owner saw nothing wrong in English — and nine of the thirteen languages
    need more than 540 (Italian 611, Portuguese 609, Russian 600).

    This class keeps ``sizeHint()`` untouched, so the combo still takes its
    natural width wherever there is room and nothing moves in a layout that
    already fits. Only the MINIMUM changes: it drops to :attr:`MIN_CHARS`
    characters' worth, and the painted text is elided with an ellipsis when the
    combo is squeezed below its natural width. The model is never touched, so
    ``currentText()``, ``itemText()``, the popup and every caller that reads the
    combo still see the full string; while text is actually elided the full
    string is offered as the tooltip.

    Use it for any combo whose entries are phrases rather than short values.
    A combo of short values loses nothing by being one of these either — it
    simply never elides.
    """

    #: Characters the combo is always wide enough for. Twelve keeps a value
    #: recognisable ("Prioritise c…") without letting one sentence dictate the
    #: width of the pane it sits in.
    MIN_CHARS = 10

    def __init__(self, *args, **kwargs):
        self._explicit_tooltip = ""
        super().__init__(*args, **kwargs)

    # -- geometry ------------------------------------------------------
    def _widest_item(self) -> int:
        fm = self.fontMetrics()
        return max((fm.horizontalAdvance(self.itemText(i))
                    for i in range(self.count())), default=0)

    def _style_chrome(self) -> int:
        """Frame + arrow + padding, asked of the style. Zero before the first
        layout pass, in which case callers fall back on Qt's own figure."""
        from PyQt6.QtWidgets import QStyleOptionComboBox
        if self.width() <= 0:
            return 0
        opt = QStyleOptionComboBox()
        self.initStyleOption(opt)
        return max(0, self.width() - self._edit_rect(opt).width())

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt override)
        """Qt's own hint, floored at what the text actually needs.

        `QComboBox.sizeHint()` is computed and cached the first time it is
        asked, which is BEFORE the per-widget stylesheet is polished in — so it
        misses the QSS padding, and the widget is handed a few pixels less than
        its text needs. Harmless in a plain combo, which simply clips a little;
        here it made the box elide text that would have fitted (the Measure
        tab's Spanish "Predeterminado de Argyll" lost its last four characters
        in a box that had room for them). Same trap as the QSS-padding note in
        ui/styles.py.
        """
        base = super().sizeHint()
        chrome = self._style_chrome()
        if chrome <= 0:
            return base
        return QSize(max(base.width(), self._widest_item() + chrome + 2),
                     base.height())

    def minimumSizeHint(self) -> QSize:  # noqa: N802 (Qt override)
        base = super().minimumSizeHint()
        fm = self.fontMetrics()
        # The chrome (frame, arrow, padding) is whatever the style says it is:
        # take it from the difference between the full hint and the widest
        # item's text, rather than guessing a constant that a stylesheet change
        # would quietly invalidate.
        chrome = self._style_chrome() or max(0, base.width() - self._widest_item())
        want = chrome + fm.horizontalAdvance("x") * self.MIN_CHARS
        return QSize(min(base.width(), want), base.height())

    # -- elided painting ----------------------------------------------
    def _edit_rect(self, opt) -> QRect:
        return self.style().subControlRect(
            QStyle.ComplexControl.CC_ComboBox, opt,
            QStyle.SubControl.SC_ComboBoxEditField, self)

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt override)
        from PyQt6.QtWidgets import QStyleOptionComboBox, QStylePainter
        painter = QStylePainter(self)
        painter.setPen(self.palette().color(QPalette.ColorRole.Text))
        opt = QStyleOptionComboBox()
        self.initStyleOption(opt)
        avail = self._edit_rect(opt).width()
        if avail > 0 and self._overflows(opt.currentText, avail):
            opt.currentText = self.fontMetrics().elidedText(
                opt.currentText, Qt.TextElideMode.ElideRight, avail)
        painter.drawComplexControl(QStyle.ComplexControl.CC_ComboBox, opt)
        painter.drawControl(QStyle.ControlElement.CE_ComboBoxLabel, opt)

    # -- tooltip -------------------------------------------------------
    def setToolTip(self, text: str) -> None:  # noqa: N802 (Qt override)
        """Remember the caller's tooltip so the elision tooltip can be taken
        away again without erasing it."""
        self._explicit_tooltip = text or ""
        super().setToolTip(self._explicit_tooltip)

    def _overflows(self, text: str, avail: int) -> bool:
        """*text* does not fit into *avail* pixels of the closed box."""
        return self.fontMetrics().horizontalAdvance(text) > avail

    def _is_cut(self) -> bool:
        """The chosen entry is wider than the closed box shows."""
        from PyQt6.QtWidgets import QStyleOptionComboBox
        opt = QStyleOptionComboBox()
        self.initStyleOption(opt)
        avail = self._edit_rect(opt).width()
        return avail > 0 and self._overflows(opt.currentText, avail)

    def _refresh_elide_tooltip(self) -> None:
        super().setToolTip(self.currentText()
                           if self._is_cut() and not self._explicit_tooltip
                           else self._explicit_tooltip)

    def event(self, event) -> bool:  # noqa: N802 (Qt override)
        # Worked out when it is about to be shown: the entry may have changed since the last
        # resize, also with the signals blocked, and a box that was never laid out has no width
        # to judge by (4.3.123).
        if event.type() == QEvent.Type.ToolTip:
            self._refresh_elide_tooltip()
        return super().event(event)

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt override)
        super().resizeEvent(event)
        self._refresh_elide_tooltip()

    def showEvent(self, event) -> None:  # noqa: N802 (Qt override)
        super().showEvent(event)
        self._refresh_elide_tooltip()


def own_tooltip(widget) -> str:
    """The tooltip the APP gave *widget*, for code that keeps it and puts it
    back later. `toolTip()` of a combo box with a shortened entry is that
    entry's full text: kept and put back, it would stay on every later entry
    (4.3.131)."""
    own = getattr(widget, "_explicit_tooltip", None)
    return widget.toolTip() if own is None else own


class WideListComboBox(ElidingComboBox):
    """An :class:`ElidingComboBox` whose open list still shows every entry
    whole: the list is made wider than the box where an entry needs it, and
    only there, and is kept on the screen."""

    def _list_width(self) -> int:
        """The width the open list needs for its longest entry."""
        need = self._widest_item() + FullTextComboBox.POPUP_SLACK
        if self.count() > self.maxVisibleItems():       # it scrolls
            need += self.style().pixelMetric(
                QStyle.PixelMetric.PM_ScrollBarExtent, None, self.view())
        return need

    def showPopup(self) -> None:  # noqa: N802 (Qt override)
        need = self._list_width()
        wider = need > self.width()
        self.view().setMinimumWidth(need if wider else 0)
        super().showPopup()
        # Qt places the list for the width of the BOX, so a wider one beside
        # the right edge of the screen would run off it.
        screen = self.screen()
        if wider and screen is not None:
            frame, area = self.view().window(), screen.availableGeometry()
            x = max(area.left(), min(frame.x(),
                                     area.right() + 1 - frame.width()))
            if x != frame.x():
                frame.move(x, frame.y())


class SameSizeComboBox(WideListComboBox):
    """A :class:`WideListComboBox` that asks for exactly the room a plain
    combo box asks for, so putting one in place of a `NoScrollComboBox` moves
    nothing: only a chosen entry that is cut there ends in "…" here, with its
    full text on hover.

    For the option rows of `ui/parameter_widget.py` and other boxes whose
    width is given (4.3.131). Where the box or the row it stands in has a
    tooltip (why the row is locked, say), hovering shows the entry's text and
    that tooltip under it."""

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt override)
        return NoScrollComboBox.sizeHint(self)

    def minimumSizeHint(self) -> QSize:  # noqa: N802 (Qt override)
        return NoScrollComboBox.minimumSizeHint(self)

    def _overflows(self, text: str, avail: int) -> bool:
        """By the drawn letters, not by the text's advance: that is a pixel
        more for most letters and half a character more after a full-width
        bracket, and an entry that is whole today has to stay whole."""
        if not super()._overflows(text, avail):
            return False
        ink = self.fontMetrics().tightBoundingRect(text)
        return ink.x() + ink.width() > avail

    def _refresh_elide_tooltip(self) -> None:
        if not self._is_cut():
            QComboBox.setToolTip(self, self._explicit_tooltip)
            return
        why, w = self._explicit_tooltip, self.parentWidget()
        while not why and w is not None and not w.isWindow():
            why, w = w.toolTip(), w.parentWidget()
        full = self.currentText()
        QComboBox.setToolTip(self, f"{full}\n\n{why}" if why else full)


class FullTextComboBox(ElidingComboBox):
    """A combo whose chosen text is ALWAYS fully readable, closed and open.

    For a combo that offers whole sentences (the Barbieri ready-made sizes,
    ~430 px in English, more in some languages) where an ellipsis hides
    exactly the part that tells two entries apart.

    * Closed: the text runs from the left edge of the edit field to the
      drop-down button (:meth:`_text_rect`, the ONE rectangle that both the
      height and the painting use) and is word-wrapped inside it. The box is
      as tall as the LONGEST entry needs, fixed for the language, so choosing
      another entry never moves the controls below. It keeps
      :class:`ElidingComboBox`'s small minimum WIDTH, so it can never widen
      a locked pane.
    * Open: the drop-down list is at least as wide as its widest entry and
      never elides one.
    """

    #: Room the drop-down view needs beside the text: item padding + frame.
    POPUP_SLACK = 28
    #: Gap kept between the text and the drop-down button.
    TEXT_GAP = 4
    _FLAGS = int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
                 | Qt.TextFlag.TextWordWrap)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.currentIndexChanged.connect(self._text_changed)
        self.model().rowsInserted.connect(self._text_changed)
        self.model().modelReset.connect(self._text_changed)

    # -- the one rectangle and the one measure --------------------------
    def _text_rect(self) -> QRect:
        """Where the text is painted AND measured: from the edit field's
        left edge to the drop-down button (the style's edit field keeps
        padding beside the button that a wrapped text can use)."""
        from PyQt6.QtWidgets import QStyleOptionComboBox
        opt = QStyleOptionComboBox()
        self.initStyleOption(opt)
        edit = self._edit_rect(opt)
        arrow = self.style().subControlRect(
            QStyle.ComplexControl.CC_ComboBox, opt,
            QStyle.SubControl.SC_ComboBoxArrow, self)
        right = edit.right()
        if arrow.isValid() and arrow.left() - self.TEXT_GAP > right:
            right = arrow.left() - self.TEXT_GAP
        return QRect(edit.left() + 2, edit.top(),
                     max(0, right - edit.left() - 2), edit.height())

    def _text_height(self, text: str, width: int) -> int:
        """Height the text needs when painted wrapped into *width*."""
        rect = self.fontMetrics().boundingRect(
            QRect(0, 0, max(width, 20), 100000), self._FLAGS, text)
        return rect.height()

    def _wanted_height(self) -> int:
        """Box height for the longest entry (fixed for the language)."""
        one = ElidingComboBox.sizeHint(self).height()
        width = self._text_rect().width() if self.width() > 0 else 0
        if width <= 0:
            return one
        fm = self.fontMetrics()
        need = max((self._text_height(self.itemText(i), width)
                    for i in range(self.count())), default=fm.lineSpacing())
        return one + max(0, need - fm.lineSpacing())

    def _sync_height(self) -> None:
        want = self._wanted_height()
        changed = False
        if want != self.minimumHeight():
            self.setMinimumHeight(want)
            changed = True
        # The app gives its combos a 26 px maximum height; a minimum above
        # a maximum is resolved to the maximum by the layout, which then
        # reserves 26 px for a 38 px box and lets it overlap the next row.
        if self.maximumHeight() < want:
            self.setMaximumHeight(want)
            changed = True
        if changed:
            self.updateGeometry()

    def _text_changed(self, *_args) -> None:
        self._sync_height()
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt override)
        base = super().sizeHint()
        return QSize(base.width(), max(base.height(), self._wanted_height()))

    def minimumSizeHint(self) -> QSize:  # noqa: N802 (Qt override)
        base = super().minimumSizeHint()
        return QSize(base.width(), max(base.height(), self._wanted_height()))

    def event(self, e) -> bool:  # noqa: N802 (Qt override)
        ok = super().event(e)
        if e.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange,
                        QEvent.Type.Polish, QEvent.Type.PolishRequest,
                        QEvent.Type.Show, QEvent.Type.Resize):
            self._sync_height()
        return ok

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt override)
        from PyQt6.QtWidgets import QStyleOptionComboBox, QStylePainter
        painter = QStylePainter(self)
        opt = QStyleOptionComboBox()
        self.initStyleOption(opt)
        text = opt.currentText
        opt.currentText = ""
        painter.drawComplexControl(QStyle.ComplexControl.CC_ComboBox, opt)
        group = (QPalette.ColorGroup.Disabled if not self.isEnabled()
                 else QPalette.ColorGroup.Active)
        painter.setPen(opt.palette.color(group, QPalette.ColorRole.Text))
        painter.setFont(self.font())
        painter.drawText(self._text_rect(), self._FLAGS, text)

    def showPopup(self) -> None:  # noqa: N802 (Qt override)
        view = self.view()
        view.setTextElideMode(Qt.TextElideMode.ElideNone)
        view.setMinimumWidth(max(self.width(), self._widest_item()
                                 + self.POPUP_SLACK))
        super().showPopup()


class ValueWidthComboBox(ElidingComboBox):
    """A combo sized by the value it is SHOWING, not by its longest entry.

    :class:`ElidingComboBox` keeps Qt's habit of *asking* for the width of the
    longest entry and only lowers the minimum. That is right where the panel
    can afford the longest entry and merely prefers not to insist on it — the
    Create Chart and Measure panels, where the combo takes its natural width
    whenever there is room.

    It is wrong where the panel can never afford it. Then the preferred width
    is one nothing will ever grant, the combo is squeezed to its ten-character
    minimum, and the value on screen is elided from the first frame — including
    the default, before the user has touched anything.

    This one asks for the width of the string that is actually there:

    * ``sizeHint`` follows the current value, so a panel measured from its
      content reserves what the value on screen needs, in whatever language
      that value happens to be;
    * ``minimumSizeHint`` INSISTS on the value the combo opened with — its
      default — so the window opens readable and stays that way;
    * a longer value chosen afterwards does NOT move the minimum, so it can
      never push a panel wider than the width the window was measured at. It
      elides instead, with an ellipsis and the full text in the tooltip.

    Sizing to the current value is the only unit that survives translation. A
    character count is a guess made in English: "Map chart white to perfect
    white (default)" is 316 px and its Russian is 390, so eighteen characters
    is comfortable in one catalogue and cuts a word in half in another.
    """

    def __init__(self, *args, **kwargs):
        #: The value the combo opened with — captured the first time a layout
        #: asks how big it is, which is after its items and its saved value are
        #: in. `None` until then; `_fit_text()` falls back to the live value.
        self._opened_with = None
        super().__init__(*args, **kwargs)
        # A bound method, never a self-capturing lambda — see
        # tests/test_a_scrollbar_signal_never_takes_a_lambda.py.
        self.currentIndexChanged.connect(self._on_value_changed)

    def _on_value_changed(self, *_a) -> None:
        """The width this combo asks for follows the value, and so does the
        tooltip that carries the full text when the value does not fit.

        `ElidingComboBox` refreshes that tooltip on resize and on show only,
        which is enough for a combo whose value never changes under it. Here
        the value changing IS the case that elides.
        """
        self.updateGeometry()
        self._refresh_elide_tooltip()

    # -- geometry ------------------------------------------------------
    def _width_for(self, text: str) -> int:
        """The width Qt says this combo needs to show *text*.

        `sizeFromContents` is the same computation Qt runs for its own
        `sizeHint`, so this reproduces the hint of an AdjustToContents combo
        holding that one string, to the pixel. Once the widget has a geometry
        the real chrome is known (`_style_chrome`, which includes the QSS
        padding Qt's cached hint misses) and the larger of the two is taken.
        """
        from PyQt6.QtWidgets import QStyleOptionComboBox
        fm = self.fontMetrics()
        opt = QStyleOptionComboBox()
        self.initStyleOption(opt)
        want = self.style().sizeFromContents(
            QStyle.ContentsType.CT_ComboBox, opt,
            QSize(fm.boundingRect(text).width(), fm.height()), self).width()
        chrome = self._style_chrome()
        if chrome > 0:
            want = max(want, fm.horizontalAdvance(text) + chrome + 2)
        return want

    def _fit_text(self) -> str:
        """The value the minimum is held at, captured on first ask."""
        if self._opened_with is None and self.count():
            self._opened_with = self.currentText()
        return self._opened_with or self.currentText()

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt override)
        base = super().sizeHint()       # the longest entry — never exceed it
        want = max(self._width_for(self.currentText()),
                   self._width_for(self._fit_text()))
        return QSize(min(base.width(), want), base.height())

    def minimumSizeHint(self) -> QSize:  # noqa: N802 (Qt override)
        base = super().minimumSizeHint()    # ElidingComboBox's 10-char floor
        want = min(super().sizeHint().width(), self._width_for(self._fit_text()))
        return QSize(max(base.width(), want), base.height())


class NoScrollSpinBox(QSpinBox):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setStyleSheet(_input_bg_qss())

    def wheelEvent(self, event):
        if self.hasFocus():
            super().wheelEvent(event)
        else:
            event.ignore()


class NoScrollDoubleSpinBox(QDoubleSpinBox):
    """Every number field in ChromIQ with a decimal point is one of these.

    IT ACCEPTS BOTH SEPARATORS, AND THAT IS NOT A CONVENIENCE — IT IS A BUG FIX.
    A spin box runs on the SYSTEM locale, so on a German machine the decimal
    separator is a comma. ChromIQ writes its numbers the English way everywhere
    else: the tooltips say 0.7, the ArgyllCMS flag documentation says 0.7, and
    the live command preview under the field says -T0.70. Type what you are
    told to type and the box rejects the "." keystroke, the digits close up, and
    0.7 silently becomes 07, which is 7.0. In range, no warning, nothing on
    screen disagreeing with anything else.

    Measured on screen, 2026-08-28, on a real de_DE machine: all fourteen of
    them. The expensive one is the patch-consistency tolerance, where the app
    really sent `chartread -T7.00` instead of `-T0.70` — telling the instrument
    to accept a strip ten times further out of agreement than the person asked
    for, which is a measurement that looks fine and is not. The dE
    re-measurement threshold does the mirror thing: ask for 0.7, get 7.0, and no
    strip is ever flagged.

    So both "." and "," are read as the decimal point, whichever one the locale
    itself uses. Basti ruled on 2026-08-28 that a comma is ALWAYS a decimal
    point here, never a thousands separator: 1,250 is one and a quarter, not one
    thousand two hundred and fifty. Of these fields only two have a range that
    reaches four digits, and neither is somewhere a person would reach for a
    thousands separator, so the alternative — refusing anything ambiguous —
    would interrupt typing to prevent a case that barely exists.

    NOT fixed with `QLocale.setDefault(C)`, which was the first idea and is
    measurably worse: under C, typing 0,7 gives 7.0. That does not fix the bug,
    it aims it at the people whose keyboard habit is the comma.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # The decimal mark of ChromIQ's language, like every number beside the
        # field, not the computer's: English Preferences on a German Mac
        # showed "0,60 s" next to "2.10 s" (4.3.138)
        from PyQt6.QtCore import QLocale
        from core.i18n import uses_decimal_comma
        self.setLocale(QLocale(QLocale.Language.German)
                       if uses_decimal_comma() else QLocale.c())
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setStyleSheet(_input_bg_qss())

    def _normalised(self, text: str) -> str:
        """*text* with whichever separator is not this locale's swapped for the
        one that is. Leaves anything else exactly as typed."""
        want = self.locale().decimalPoint()
        other = "," if want == "." else "."
        return text.replace(other, want) if other in text else text

    def validate(self, text, pos):        # noqa: N802 — Qt's name
        return super().validate(self._normalised(text), pos)

    def valueFromText(self, text):        # noqa: N802 — Qt's name
        return super().valueFromText(self._normalised(text))

    def wheelEvent(self, event):
        if self.hasFocus():
            super().wheelEvent(event)
        else:
            event.ignore()


class GatedPushButton(QPushButton):
    """A button that a standing reason can hold greyed, whatever its callers ask.

    Create Chart's Generate button is two things at once: a control, and THE
    marker every chart build reads to know whether a build is in flight
    (`TabChart._chart_build_in_flight`): about ten build paths disable it on the
    way in and enable it on the way out. A strip or patch pattern ArgyllCMS
    cannot read (forum report, 2026-10-03) must grey it too, and must not be
    undone by the next build that finishes, nor be mistaken for a build.

    So the two are kept apart. ``setEnabled`` records what the build paths want
    (:meth:`wanted_enabled`), :meth:`set_gate` records a reason to hold it off,
    and the widget shows ``wanted and not gated``.
    """

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._wanted = True
        self._gate: "str | None" = None

    def setEnabled(self, on: bool) -> None:      # noqa: N802 — Qt's name
        self._wanted = bool(on)
        super().setEnabled(self._wanted and not self._gate)

    def setDisabled(self, off: bool) -> None:    # noqa: N802 — Qt's name
        self.setEnabled(not off)

    def wanted_enabled(self) -> bool:
        """What the callers last asked for, ignoring the gate."""
        return self._wanted

    def gate(self) -> "str | None":
        return self._gate

    def set_gate(self, reason: "str | None") -> None:
        """Hold the button off for *reason*, or release it with None."""
        self._gate = reason or None
        super().setEnabled(self._wanted and not self._gate)


class WrappingCheckBox(QCheckBox):
    """A check box whose label wraps instead of setting a floor for the panel.

    ``QCheckBox`` has no word-wrap: its ``minimumSizeHint()`` is the indicator
    plus the whole label on one line, and it CLIPS rather than eliding when it
    is given less. So one long option — Russian's
    "Краевые разделители (обрамляют каждую полосу)", 354 px — becomes a hard
    floor for the grid column it sits in, and through it for the Create Chart
    pane, which is locked at 580 px. That is the same fault
    :class:`ElidingComboBox` fixes for combos, in the one widget class where
    eliding would be wrong: dropping words from an option label leaves the user
    guessing what the option does.

    So the label wraps. The minimum becomes the indicator plus the longest
    single WORD, the preferred size is unchanged (one line — nothing moves in a
    layout that already fits), and the height grows by a line only when the
    text genuinely cannot fit on one.

    Both the indicator and each line of text are drawn through the style
    (``PE_IndicatorCheckBox`` / ``CE_CheckBoxLabel``), so the stylesheet's
    ``QCheckBox::indicator`` rules — which is where the accent colour, the
    hover border and the disabled greys live — keep applying. ``text()`` still
    returns the whole label, so every caller and every test that looks a box up
    by its text is unaffected.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        sp = self.sizePolicy()
        sp.setHeightForWidth(True)
        # A QCheckBox ships with QSizePolicy.Minimum horizontally, and
        # `qSmartMinSize` only consults `minimumSizeHint()` for a policy that
        # carries the SHRINK flag — for Minimum it takes `max(sizeHint,
        # minimumSizeHint)`, i.e. the whole label on one line, and the override
        # below would never be looked at. (QComboBox is Expanding, which is why
        # ElidingComboBox needs no equivalent.) Preferred keeps the same
        # preferred width and adds permission to go under it.
        sp.setHorizontalPolicy(QSizePolicy.Policy.Preferred)
        self.setSizePolicy(sp)

    # -- geometry ------------------------------------------------------
    def _label_rect(self) -> QRect:
        from PyQt6.QtWidgets import QStyleOptionButton
        opt = QStyleOptionButton()
        self.initStyleOption(opt)
        return self.style().subElementRect(
            QStyle.SubElement.SE_CheckBoxContents, opt, self)

    def _chrome_width(self) -> int:
        """Everything the label does NOT get: indicator, spacing, margins."""
        return max(0, self.width() - self._label_rect().width())

    @staticmethod
    def _shown(text: str) -> str:
        """The text as it is PAINTED: `&&` is an escaped ampersand and `&x` a
        mnemonic, so neither is a character wide on screen. Wrapping works on
        the raw string — the lines are handed back to the style, which does the
        un-escaping itself — but every measurement uses this."""
        return text.replace("&&", "&")

    @staticmethod
    def _units(text: str) -> list:
        """The label as ``(piece, glue)`` pairs a line may break between.

        A space is the only break a Latin, Cyrillic or Greek label has, so
        there a piece is a word and its glue a space. JAPANESE AND CHINESE ARE
        WRITTEN WITHOUT SPACES (B8-757): split on whitespace, the whole of
        "余白のガイド線をプレビューに表示（長い点線）" was one word, so the box
        could not wrap at all and clipped 38 px on Create Chart at 1280 x 800.
        A word holding such a script is broken at its Unicode line-break
        opportunities instead, glued with nothing, which is where the
        language itself allows a line to end.
        """
        from PyQt6.QtCore import QTextBoundaryFinder
        out = []
        for word in text.split():
            if not any("\u2e80" <= c <= "\u9fff" or "\uac00" <= c <= "\ud7af"
                       or "\uff00" <= c <= "\uffef" for c in word):
                out.append((word, " "))
                continue
            bf = QTextBoundaryFinder(QTextBoundaryFinder.BoundaryType.Line,
                                     word)
            start, first = 0, True
            while True:
                end = bf.toNextBoundary()
                if end == -1 or end > len(word):
                    break
                if end > start:
                    out.append((word[start:end], " " if first else ""))
                    first = False
                    start = end
            if start < len(word):
                out.append((word[start:], " " if first else ""))
        return out

    def _lines(self, width: int) -> list:
        """Greedy word wrap of the label into *width* pixels. Lines are RAW
        (still escaped), because they are drawn through the style."""
        fm = self.fontMetrics()
        units = self._units(self.text())
        if not units:
            return [""]
        lines, cur = [], units[0][0]
        for piece, glue in units[1:]:
            trial = f"{cur}{glue}{piece}"
            if fm.horizontalAdvance(self._shown(trial)) <= width:
                cur = trial
            else:
                lines.append(cur)
                cur = piece
        lines.append(cur)
        return lines

    def minimumSizeHint(self) -> QSize:  # noqa: N802 (Qt override)
        base = super().minimumSizeHint()
        fm = self.fontMetrics()
        words = [piece for piece, _glue in self._units(self.text())]
        if not words:
            return base
        widest_word = max(fm.horizontalAdvance(self._shown(w)) for w in words)
        # The chrome cannot be read off self.width() before the first layout
        # pass, so take it from the un-wrapped hint and the whole label.
        chrome = max(0, base.width() - fm.horizontalAdvance(
            self._shown(self.text())))
        return QSize(min(base.width(), chrome + widest_word), base.height())

    def hasHeightForWidth(self) -> bool:  # noqa: N802 (Qt override)
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802 (Qt override)
        one_line = super().sizeHint().height()
        fm = self.fontMetrics()
        chrome = max(0, super().sizeHint().width() - fm.horizontalAdvance(
            self._shown(self.text())))
        avail = max(1, width - chrome)
        n = len(self._lines(avail))
        if n <= 1:
            return one_line
        return max(one_line, n * fm.lineSpacing() + (one_line - fm.height()))

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt override)
        """Claim the height the wrapped label needs.

        `heightForWidth` alone is not enough here. A QGridLayout will ask an
        item for it, but only if every layout and widget BETWEEN this box and
        the window passes the flag up — and QGroupBox, which every group in this
        panel is, does not. The Russian option
        "Краевые разделители (обрамляют каждую полосу)" duly wrapped and then
        painted one line into a one-line row, so it read
        "Краевые разделители (обрамляют" and the rest was gone: a worse fault
        than the one being fixed.

        Asking for the height directly works whatever the parents do. It
        settles after one extra pass, because the second resize computes the
        same number and changes nothing.
        """
        super().resizeEvent(event)
        need = self.heightForWidth(self.width())
        if need > 0 and self.minimumHeight() != need:
            self.setMinimumHeight(need)

    # -- painting ------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802 (Qt override)
        """Draw the indicator, then the whole wrapped label, in TWO style calls.

        ONE CALL PER LABEL, NOT ONE PER LINE — AND THAT IS THE POINT.
        This used to run ``drawControl(CE_CheckBoxLabel, …)`` once per wrapped
        line, each with a freshly built ``QStyleOptionButton`` and a rect this
        method computed itself. On the owner's Windows 11 ARM64 VM
        (2026-09-03), a test worker died with
        ``Windows fatal exception: access violation`` inside that call, in the
        multi-line branch — twice, in two independent `--runslow` attempts, and
        it took the whole session with it. The single-line branch, which makes
        exactly one ordinary style call, has never been implicated.

        **The mechanism was never named.** It could not be reproduced on macOS:
        no garbage collection ever runs inside this paint (0 of 39,339
        collections over a full suite), the painter is never inactive, no rect
        is ever invalid, Qt emits no message, and deliberately painting a
        deleted widget raises `RuntimeError` rather than faulting. So this is
        not "the fix" in the sense of a bug understood and removed; it is the
        multi-line path being made structurally identical to the single-line
        path, which is the branch the crash has never touched.

        Everything else it buys is worth having on its own:

        * ``N + 1`` entries into the style become ``2``, whatever N is.
        * The per-line rects and the per-line option copies are gone. Qt lays
          the lines out, through the same ``QStyle::drawItemText`` the style
          would have used anyway — ``\\n`` is a hard line break to
          ``QPainter::drawText(rect, flags, text)`` unless ``TextSingleLine``
          is set, and neither QCommonStyle nor QStyleSheetStyle sets it.
        * ``&`` handling, the palette role, the disabled shading and the
          stylesheet's rules all stay where they were: inside the style.

        **Proved pixel-identical**, 440 renders each on Fusion and on the macOS
        style — every label in `tests/test_wrapping_checkbox_paints_in_two_calls.py`
        crossed with ten widths and the four checked/focused combinations.
        The one way the two could differ is a font with non-zero *leading*:
        Qt inserts the leading above each laid-out line, so every line would sit
        `fm.leading()` px lower than the hand-placed loop put it. Both fonts
        measured here report ``leading == 0`` (`lineSpacing == height`), which
        is why the images match exactly.
        """
        from PyQt6.QtWidgets import QStyleOptionButton, QStylePainter
        opt = QStyleOptionButton()
        self.initStyleOption(opt)
        painter = QStylePainter(self)
        style = self.style()
        text_rect = style.subElementRect(
            QStyle.SubElement.SE_CheckBoxContents, opt, self)
        lines = self._lines(text_rect.width())
        fm = self.fontMetrics()

        ind = QStyleOptionButton(opt)
        ind.rect = style.subElementRect(
            QStyle.SubElement.SE_CheckBoxIndicator, opt, self)
        label = QStyleOptionButton(opt)
        label.rect = text_rect

        if len(lines) > 1:
            # Sit the indicator on the FIRST line rather than in the middle of
            # a two-line block, which is where a centred one would land.
            ind.rect.moveTop(text_rect.top()
                             + max(0, (fm.lineSpacing() - ind.rect.height()) // 2))
            # The lines are RAW (still `&`-escaped): the style un-escapes them.
            label.text = "\n".join(lines)
            total = len(lines) * fm.lineSpacing()
            label.rect = QRect(text_rect.left(),
                               text_rect.top()
                               + max(0, (text_rect.height() - total) // 2),
                               text_rect.width(), total)

        painter.drawPrimitive(QStyle.PrimitiveElement.PE_IndicatorCheckBox, ind)
        painter.drawControl(QStyle.ControlElement.CE_CheckBoxLabel, label)


class RowWrappingCheckBox(WrappingCheckBox):
    """A `WrappingCheckBox` for one row of a form: the row keeps the height it
    has with a plain check box while the label is on one line.

    One item that answers `hasHeightForWidth` switches every layout around it
    to that arithmetic, which made the "Colours to test" row 2 px taller in
    every language. The second line does not need it: `resizeEvent` claims the
    height through the minimum."""

    def hasHeightForWidth(self) -> bool:  # noqa: N802 (Qt override)
        return False


class WrappingButtonRow(QLayout):
    """A row of buttons that becomes two (or three) rows when the labels are
    too long for the width it has been given.

    WHY THIS EXISTS
    ---------------
    Create Chart ▸ Manual is inside a pane pinned at 580 px, and its layout-
    engine preset bar holds three buttons whose labels are full sentences in
    most languages ("Auf Vorgabe zurücksetzen", "Återställ till
    förinställning"). A plain ``QHBoxLayout`` answers "I need the sum of them",
    which for German is 592 px against a 540 px viewport and for Swedish 687 —
    so the pane was clipped on the right, with the horizontal scroll bar pinned
    off so nothing showed that it had happened. The owner reported it five
    times.

    Shortening the labels was the obvious treatment and it is not a fix: it
    puts a character budget on every translator, for every language now and
    every language later, and the budget is about 56 characters across the
    three labels. Eliding them is worse — the button then reads "AUF VORGABE
    ZURÜCK…", which is the very complaint. Wrapping is the only arrangement
    that is correct by construction: **the widest SINGLE button is the floor,
    not the sum**, and no button ever paints text it does not have room for.

    HOW IT PACKS
    ------------
    Greedy, in order, by each item's *minimum* width — which for a button in
    this app is the per-label ``min-width`` rule :func:`fit_button_width`
    writes, i.e. exactly the width its text needs in Menlo capitals. A line
    takes another button while the line still fits; otherwise it starts a new
    one. Each finished line is then **justified**: the space left over is
    shared out equally among that line's buttons, so a row that does fit on one
    line looks precisely as it did before — three equal buttons filling the
    panel — and a row that does not looks like the same block, wrapped.

    The packing is done from actual widths and not from a uniform column, on
    purpose: Italian needs 157 + 141 + 188 = 498 px and fits on one line, while
    three columns of its widest button would need 576 and would have wrapped it
    for no reason.

    BALANCED MODE (``balanced=True``)
    ---------------------------------
    Greedy fills each line to the brim, so the remainder lands on the last one
    — and because every line is justified, a remainder of one button is drawn
    at the full width of the panel. With six buttons that shows everywhere:
    the scanner window's preview block comes out 5 + 1 in ALL THIRTEEN
    languages, and 3 + 2 + 1 at the window's own floor in eleven of them,
    where 3 + 3 and 2 + 2 + 2 fit in the very same number of lines. In
    balanced mode the greedy pass still decides how MANY lines there are and
    :meth:`_balance` decides where the cuts fall. Order is never changed
    either way.
    """

    def __init__(self, parent=None, spacing: int = 6,
                 balanced: bool = False) -> None:
        super().__init__(parent)
        self._items: list = []
        self._balanced = bool(balanced)
        self.setSpacing(spacing)

    # ---- QLayout plumbing -------------------------------------------------
    def addItem(self, item) -> None:        # noqa: N802 (Qt override)
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):           # noqa: N802 (Qt override)
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index: int):           # noqa: N802 (Qt override)
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    # ---- geometry ---------------------------------------------------------
    def _visible(self) -> list:
        out = []
        for it in self._items:
            w = it.widget()
            if w is not None and w.isHidden():
                continue
            out.append(it)
        return out

    def _pack(self, width: int) -> list[list]:
        """Line breaking at *width* (the layout's own outer width).

        Greedy by default. In ``balanced`` mode the greedy answer only decides
        HOW MANY lines there are, and :meth:`_balance` then re-cuts the same
        items into that many lines as evenly as it can — see there for why.
        """
        m = self.contentsMargins()
        avail = max(1, width - m.left() - m.right())
        sp = self.spacing()
        lines: list[list] = []
        cur: list = []
        cur_w = 0
        for it in self._visible():
            need = it.minimumSize().width()
            grown = need if not cur else cur_w + sp + need
            if cur and grown > avail:
                lines.append(cur)
                cur, cur_w = [it], need
            else:
                cur, cur_w = cur + [it], grown
        if cur:
            lines.append(cur)
        if self._balanced:
            return self._balance(lines, avail, sp)
        return lines

    def _balance(self, lines: list[list], avail: int, sp: int) -> list[list]:
        """Re-cut *lines* into the SAME number of lines, as evenly as possible.

        WHY, measured on the scanner window's six preview buttons (beta 8,
        `23-buttons-flow`). Greedy fills each line to the brim and dumps the
        remainder on the last one, and every line here is JUSTIFIED — so the
        remainder is drawn at the full width of the panel. Measured over
        every block width from each language's real window floor and the next
        1200 px: greedy leaves **"Check alignment" alone on a full-width line
        in all thirteen languages**, over a band 103 px wide in Chinese and
        195 in Russian, and cuts a one-button line at the window's OWN FLOOR
        in eleven of the thirteen (3 + 2 + 1, and 2 + 3 + 1 in French).
        Neither is what the space allows: the same six buttons fit 3 + 3 and
        2 + 2 + 2 in exactly the same number of lines.

        So: the greedy pass decides the line COUNT — first-fit in order is
        optimal for that — and this pass decides where the cuts go. It walks
        every way of cutting the sequence into that many contiguous lines that
        all fit, and takes the one whose fullest line holds the fewest items,
        breaking ties on the widest line. Order is never changed, so the block
        still reads and tabs in one fixed sequence at every width.

        Off by default: the layout-engine preset bar in Create Chart has three
        buttons and cannot benefit, and its shape is measured where it stands.
        """
        items = [it for line in lines for it in line]
        n = len(lines)
        if n <= 1 or len(items) <= n:
            return lines
        widths = [it.minimumSize().width() for it in items]
        k = len(items)
        prefix = [0]
        for w in widths:
            prefix.append(prefix[-1] + w)

        def line_width(i: int, j: int) -> int:
            return prefix[j] - prefix[i] + sp * (j - i - 1)

        # dp[l][i] = the best (fullest line, widest line) for items[i:] laid
        # out over exactly l lines; cut[l][i] is where that answer's first
        # line ends.
        big = (1 << 30, 1 << 30)
        dp = [[big] * (k + 1) for _ in range(n + 1)]
        cut = [[0] * (k + 1) for _ in range(n + 1)]
        dp[0][k] = (0, 0)
        for line_no in range(1, n + 1):
            for i in range(k - 1, -1, -1):
                for j in range(i + 1, k + 1):
                    w = line_width(i, j)
                    # A single item wider than the panel still gets its own
                    # line — greedy does the same, and there is nothing else
                    # to do with it.
                    if w > avail and j > i + 1:
                        break
                    rest = dp[line_no - 1][j]
                    if rest == big:
                        continue
                    cand = (max(rest[0], j - i), max(rest[1], w))
                    if cand < dp[line_no][i]:
                        dp[line_no][i] = cand
                        cut[line_no][i] = j
        if dp[n][0] == big:
            return lines                      # nothing fits; keep greedy's
        out: list[list] = []
        i = 0
        for line_no in range(n, 0, -1):
            j = cut[line_no][i]
            out.append(items[i:j])
            i = j
        return out

    def _line_height(self, line: list) -> int:
        return max((it.sizeHint().height() for it in line), default=0)

    def hasHeightForWidth(self) -> bool:    # noqa: N802 (Qt override)
        return True

    def heightForWidth(self, width: int) -> int:   # noqa: N802 (Qt override)
        lines = self._pack(width)
        if not lines:
            return 0
        m = self.contentsMargins()
        sp = self.spacing()
        return (m.top() + m.bottom()
                + sum(self._line_height(ln) for ln in lines)
                + sp * (len(lines) - 1))

    def setGeometry(self, rect) -> None:    # noqa: N802 (Qt override)
        super().setGeometry(rect)
        lines = self._pack(rect.width())
        if not lines:
            return
        m = self.contentsMargins()
        sp = self.spacing()
        avail = max(1, rect.width() - m.left() - m.right())
        y = rect.y() + m.top()
        for line in lines:
            widths = [it.minimumSize().width() for it in line]
            spare = avail - sum(widths) - sp * (len(line) - 1)
            if spare > 0:
                # Justify: share the slack out equally, remainder to the last
                # button, so the line always ends flush with the panel edge.
                share = spare // len(line)
                widths = [w + share for w in widths]
                widths[-1] += spare - share * len(line)
            h = self._line_height(line)
            x = rect.x() + m.left()
            for it, w in zip(line, widths):
                it.setGeometry(QRect(x, y, w, h))
                x += w + sp
            y += h + sp

    def expandingDirections(self):          # noqa: N802 (Qt override)
        # NOT the QLayout default (Horizontal | Vertical). The bar sits in a
        # QVBoxLayout; claiming vertical expansion there would hand it every
        # spare pixel in the column.
        #
        # And do NOT give the host widget a FIXED vertical size policy to the
        # same end. ``QBoxLayout`` implements height-for-width by overwriting an
        # item's sizeHint and minimumSize with the computed height — it never
        # touches its MAXIMUM. Under a Fixed policy that maximum is still the
        # one-line sizeHint, so a two-line row is clamped back to one line and
        # the second line is clipped away by the parent. Measured: the bar came
        # out 38 px tall with its third button sitting at y=37.
        return Qt.Orientation.Horizontal

    def minimumSize(self) -> QSize:         # noqa: N802 (Qt override)
        """The widest SINGLE button — this is the whole point of the class.

        Height is one line's worth: the real height comes from
        :meth:`heightForWidth`, which both ``QBoxLayout`` and ``QScrollArea``
        ask for, and a multi-line floor here would reserve the space
        permanently.
        """
        m = self.contentsMargins()
        items = self._visible()
        w = max((it.minimumSize().width() for it in items), default=0)
        h = max((it.minimumSize().height() for it in items), default=0)
        return QSize(w + m.left() + m.right(), h + m.top() + m.bottom())

    def sizeHint(self) -> QSize:            # noqa: N802 (Qt override)
        m = self.contentsMargins()
        items = self._visible()
        if not items:
            return QSize(m.left() + m.right(), m.top() + m.bottom())
        w = (sum(it.sizeHint().width() for it in items)
             + self.spacing() * (len(items) - 1))
        h = max(it.sizeHint().height() for it in items)
        return QSize(w + m.left() + m.right(), h + m.top() + m.bottom())


class SuffixLockedLineEdit(QLineEdit):
    """A line edit with a locked, non-editable suffix tail.

    The user edits only the leading *base*; the *suffix* is set by the owner via
    :meth:`set_suffix` and can't be typed into, deleted, selected away or pasted
    over — it can only be changed or cleared programmatically (e.g. by an
    auto-name toggle that recomputes it from the chart settings). With an empty
    suffix it behaves exactly like a plain ``QLineEdit``.

    Enforcement is behavioural (a normal field can't visually lock part of its
    text): the suffix region is kept out of selections / the cursor, boundary
    deletes are swallowed, and a ``textChanged`` net repairs a wholesale replace.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._suffix = ""
        self._guard = False
        self.textChanged.connect(self._on_text_changed)
        self.cursorPositionChanged.connect(self._on_cursor)

    # -- public ---------------------------------------------------------
    def set_suffix(self, suffix: str) -> None:
        """Replace the locked tail, preserving the user's base text."""
        suffix = suffix or ""
        if suffix == self._suffix:
            return
        base = self.base()
        self._suffix = suffix
        self._set(base, len(base))

    def base(self) -> str:
        """The editable leading part (text without the locked suffix)."""
        t = super().text()
        if self._suffix and t.endswith(self._suffix):
            return t[: len(t) - len(self._suffix)]
        return t

    def set_base(self, base: str) -> None:
        self._set(base or "", len(base or ""))

    # -- internals ------------------------------------------------------
    def _set(self, base: str, cursor: int) -> None:
        self._guard = True
        super().setText(base + self._suffix)
        super().setCursorPosition(min(cursor, len(base)))
        self._guard = False

    def _base_end(self) -> int:
        t = super().text()
        if self._suffix and t.endswith(self._suffix):
            return len(t) - len(self._suffix)
        return len(t)

    def _clamp_selection(self) -> None:
        if not self._suffix:
            return
        end = self._base_end()
        self._guard = True
        if self.selectionStart() >= 0 and self.selectionLength() > 0:
            s = min(self.selectionStart(), end)
            e = min(self.selectionStart() + self.selectionLength(), end)
            self.setSelection(s, max(0, e - s))
        elif self.cursorPosition() > end:
            super().setCursorPosition(end)
        self._guard = False

    def keyPressEvent(self, ev) -> None:  # noqa: N802
        if self._suffix:
            end = self._base_end()
            # A forward-delete sitting at the base/suffix boundary would eat into
            # the locked tail — swallow it.
            if (ev.key() == Qt.Key.Key_Delete and self.selectionLength() == 0
                    and self.cursorPosition() >= end):
                return
            self._clamp_selection()
        super().keyPressEvent(ev)

    def insertFromMimeData(self, source) -> None:  # noqa: N802
        self._clamp_selection()      # paste lands in the base, never the suffix
        super().insertFromMimeData(source)

    def _on_cursor(self, _old: int, new: int) -> None:
        if self._guard or not self._suffix or self.selectionLength() > 0:
            return
        end = self._base_end()
        if new > end:
            self._guard = True
            super().setCursorPosition(end)
            self._guard = False

    def _on_text_changed(self, _t: str) -> None:
        # Net for a wholesale replace (e.g. select-all then paste/typing that the
        # clamps didn't catch): if the suffix is gone, treat all text as base and
        # re-append it.
        if self._guard or not self._suffix:
            return
        if not super().text().endswith(self._suffix):
            self.set_base(super().text())


class PrefixLockedLineEdit(QLineEdit):
    """A line edit with a locked, non-editable *prefix* (the mirror of
    :class:`SuffixLockedLineEdit`).

    The user edits only the trailing part; the *prefix* is set by the owner via
    :meth:`set_prefix` and can't be typed into, deleted or pasted over. Used for
    a leading descriptive name part (sortable), with the user's free text as the
    editable tail. Focusing the field drops the cursor at the start of that tail
    and scrolls it into view, so a long prefix never hides where you type.
    """

    _SEP = "-"   # joins the locked prefix to the editable tail

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._prefix = ""
        self._guard = False
        self.textChanged.connect(self._on_text_changed)
        self.cursorPositionChanged.connect(self._on_cursor)

    # -- public ---------------------------------------------------------
    def set_prefix(self, prefix: str) -> None:
        """Set the locked descriptive head (#68, Knut's model). The head is shown
        greyed and locked with a trailing ``-`` even when the tail is empty
        (``name-`` → ``name-mytext``); the user only edits the tail after it.
        Pass ``""`` to remove the lock entirely (a plain, fully editable field).
        A trailing separator on *prefix* is dropped (it's supplied
        automatically)."""
        prefix = prefix or ""
        if prefix.endswith(self._SEP):
            prefix = prefix[: -len(self._SEP)]
        if prefix == self._prefix:
            return
        tail = self.tail()
        self._prefix = prefix
        self._set(tail)

    def tail(self) -> str:
        """The editable trailing part (text after the locked prefix + separator)."""
        t = super().text()
        if not self._prefix:
            return t
        head = self._prefix + self._SEP
        if t.startswith(head):
            return t[len(head):]
        if t.startswith(self._prefix):   # transient: separator momentarily gone
            return t[len(self._prefix):]
        return t

    def set_tail(self, tail: str) -> None:
        self._set(tail or "")

    # -- internals ------------------------------------------------------
    def _full(self, tail: str) -> str:
        """Canonical text: ``prefix + '-' + tail`` whenever a prefix is set (the
        separator stays even when the tail is empty), else just the tail."""
        if not self._prefix:
            return tail
        return self._prefix + self._SEP + tail

    def _set(self, tail: str) -> None:
        self._guard = True
        super().setText(self._full(tail))
        super().setCursorPosition(len(super().text()))   # land in the tail
        self._guard = False

    def _locked_len(self) -> int:
        """Length of the non-editable head in the CURRENT text (prefix + the
        always-present separator)."""
        t = super().text()
        if not self._prefix:
            return 0
        head = self._prefix + self._SEP
        if t.startswith(head):
            return len(head)
        if t.startswith(self._prefix):   # transient (separator being re-added)
            return len(self._prefix)
        return 0

    def _clamp(self) -> None:
        if not self._prefix:
            return
        start = self._locked_len()
        self._guard = True
        if self.selectionStart() >= 0 and self.selectionLength() > 0:
            s = max(self.selectionStart(), start)
            e = max(self.selectionStart() + self.selectionLength(), start)
            self.setSelection(s, max(0, e - s))
        elif self.cursorPosition() < start:
            super().setCursorPosition(start)
        self._guard = False

    def keyPressEvent(self, ev) -> None:  # noqa: N802
        if self._prefix:
            start = self._locked_len()
            if self.selectionLength() == 0:
                # Backspace at the boundary would eat the locked head/separator;
                # forward-Delete from inside the locked head would eat a prefix
                # character. Swallow both.
                if (ev.key() == Qt.Key.Key_Backspace
                        and self.cursorPosition() <= start):
                    return
                if (ev.key() == Qt.Key.Key_Delete
                        and self.cursorPosition() < start):
                    return
            self._clamp()
        super().keyPressEvent(ev)

    def insertFromMimeData(self, source) -> None:  # noqa: N802
        self._clamp()
        super().insertFromMimeData(source)

    def focusInEvent(self, ev) -> None:  # noqa: N802
        super().focusInEvent(ev)
        if self._prefix:
            # Land in the editable tail (and let Qt scroll it into view) rather
            # than selecting the whole — locked — string.
            self.deselect()
            self.setCursorPosition(len(super().text()))

    def _on_cursor(self, _old: int, new: int) -> None:
        if self._guard or not self._prefix or self.selectionLength() > 0:
            return
        start = self._locked_len()
        if new < start:
            self._guard = True
            super().setCursorPosition(start)
            self._guard = False

    def _on_text_changed(self, _t: str) -> None:
        if self._guard or not self._prefix:
            return
        # Re-render canonically so the locked separator is always present while a
        # prefix is set (it can't be deleted to merge the head into the tail).
        t = super().text()
        canonical = self._full(self.tail())
        if t != canonical:
            self._guard = True
            super().setText(canonical)
            super().setCursorPosition(len(canonical))   # edits happen at the tail end
            self._guard = False

    def paintEvent(self, ev) -> None:  # noqa: N802
        super().paintEvent(ev)
        # Grey the locked head so it visibly reads as non-editable (#68, Knut).
        # Only when the text fits without horizontal scroll: once it scrolls, the
        # glyphs no longer start at the content's left edge and an overlay would
        # mis-paint — the always-present '-' still marks the boundary there.
        if self._prefix == "" or self.hasSelectedText():
            return
        locked = self._locked_len()
        if locked <= 0:
            return
        text = super().text()
        fm = self.fontMetrics()
        opt = QStyleOptionFrame()
        self.initStyleOption(opt)
        content = self.style().subElementRect(
            QStyle.SubElement.SE_LineEditContents, opt, self)
        if fm.horizontalAdvance(text) > content.width() - 4:
            return
        x0 = content.left() + 2
        w = fm.horizontalAdvance(text[:locked])
        rect = QRect(x0, content.top(), w, content.height())
        p = QPainter(self)
        p.fillRect(rect, self.palette().color(QPalette.ColorRole.Base))
        p.setFont(self.font())
        p.setPen(self.palette().color(QPalette.ColorRole.PlaceholderText))
        p.drawText(rect, int(Qt.AlignmentFlag.AlignVCenter
                             | Qt.AlignmentFlag.AlignLeft), text[:locked])
        p.end()


def full_text_tooltip(text: str, help_tip: str = "") -> str:
    """A tooltip that shows a field's whole *text*, then its *help_tip*.

    Rich text, so Qt wraps a long text inside the tooltip instead of drawing
    one line across the screen. An empty text leaves the help alone.
    """
    import html as _html
    text = text or ""
    help_tip = help_tip or ""
    if not text.strip():
        return help_tip
    out = "<qt>" + _html.escape(text, quote=False)
    if help_tip:
        if Qt.mightBeRichText(help_tip):
            body = help_tip
            for tag in ("<qt>", "</qt>", "<html>", "</html>"):
                body = body.replace(tag, "")
        else:
            body = _html.escape(help_tip, quote=False).replace("\n", "<br>")
        out += "<br><br>" + body
    return out + "</qt>"


class HeadFirstLineEdit(PrefixLockedLineEdit):
    """A one-line field that shows a long text from its BEGINNING.

    Knut asked, Basti decided (2026-11-30): when a project or run is opened
    or switched, the project name, the run description and the chart notes
    were filled with ``setText``, which leaves the cursor at the END, so a
    long text showed only its tail. Text put in by code now lands with the
    cursor at position 0 and the view scrolled to the left; typing is
    untouched. When the field cannot show the whole text, its tooltip carries
    it (then any help text the field was given), because the field never
    grows a scroll bar.
    """

    def __init__(self, *args, **kwargs):
        self._help_tip = ""
        super().__init__(*args, **kwargs)
        self.textChanged.connect(self._refresh_full_text_tip)

    def setText(self, text: str) -> None:  # noqa: N802 (Qt override)
        text = text or ""
        if text == super().text() and self.hasFocus():
            # Never move the cursor under a person who is typing in this
            # field (QLineEdit.setText would put it at the end even here).
            return
        super().setText(text)
        self.show_beginning()
        self._refresh_full_text_tip()

    def show_beginning(self) -> None:
        """Cursor to position 0, so the view shows the start of the text."""
        if self.hasSelectedText():
            self.deselect()
        self.setCursorPosition(0)

    def setToolTip(self, text: str) -> None:  # noqa: N802 (Qt override)
        """Remember the help text; the full text is put in front of it."""
        self._help_tip = text or ""
        self._refresh_full_text_tip()

    def help_tooltip(self) -> str:
        return self._help_tip

    def text_fits(self) -> bool:
        """Whether the whole text is visible in the field as it is now."""
        from PyQt6.QtWidgets import QStyleOptionFrame
        opt = QStyleOptionFrame()
        self.initStyleOption(opt)
        room = self.style().subElementRect(
            QStyle.SubElement.SE_LineEditContents, opt, self).width()
        # Qt keeps a small margin on each side of the text.
        return self.fontMetrics().horizontalAdvance(super().text()) <= room - 4

    def _refresh_full_text_tip(self, *_a) -> None:
        # The whole text only when the field cannot show it all.
        text = "" if self.text_fits() else super().text()
        super().setToolTip(full_text_tooltip(text, self._help_tip))

    def resizeEvent(self, ev) -> None:  # noqa: N802 (Qt override)
        super().resizeEvent(ev)
        self._refresh_full_text_tip()


class ElidingLabel(QLabel):
    """Single-line label that middle-elides overflowing text with ``(...)``.

    A long file path used to expand the label to its full natural width and
    squeeze the adjacent "Load" button. This label reports a zero minimum
    width (size policy ``Ignored``) so it never pushes its neighbours, and
    middle-elides whatever no longer fits the available width — keeping the
    start of the path and the filename at the end both visible. The full,
    un-elided text is preserved and exposed as a hover tooltip and via
    ``text()``.
    """

    _SEP = "(...)"

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._full_text = ""
        self.setWordWrap(False)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setText(text)

    def setText(self, text: str) -> None:  # type: ignore[override]
        self._full_text = text or ""
        self._apply_elision()

    def text(self) -> str:  # type: ignore[override]
        """Return the full, un-elided text (not what is currently painted)."""
        return self._full_text

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._apply_elision()

    def _apply_elision(self) -> None:
        fm = self.fontMetrics()
        avail = self.width()
        full = self._full_text
        if avail <= 0 or fm.horizontalAdvance(full) <= avail:
            super().setText(full)
            self.setToolTip("")
            return
        budget = avail - fm.horizontalAdvance(self._SEP)
        if budget <= 0:
            super().setText(self._SEP)
            self.setToolTip(full)
            return
        # Grow head and tail one character at a time, alternating, until the
        # next character would overflow the budget either side of the separator.
        head, tail = "", ""
        i, j = 0, len(full) - 1
        take_head = True
        while i <= j:
            ch = full[i] if take_head else full[j]
            if fm.horizontalAdvance(head + ch + tail) > budget:
                break
            if take_head:
                head += ch
                i += 1
            else:
                tail = ch + tail
                j -= 1
            take_head = not take_head
        super().setText(f"{head}{self._SEP}{tail}")
        self.setToolTip(full)


def rewrap_button_label(btn, room_px: int) -> bool:
    """Re-flow a button's label so its WIDEST LINE fits ``room_px``.

    Why this exists, and why it is not elision. A ChromIQ button's label is
    written with its own line break -- `"Print\nCurrent Page"` -- and a
    translator keeps that break where their words want it. `fit_button_width`
    then sizes the button from the widest LINE, so one long line decides the
    button's width and, through it, whether four of them fit the 580 px pane.

    Sebastian, 2026-09-21, on the Print Chart row in Ukrainian: all four
    buttons cut at both ends, and then, when the row was allowed to wrap,
    *"buttons on the bottom are now in two rows, but should be one like
    everywhere else"*. Both are right: the ROW must stay one row, and the text
    has to fit inside it. English already wraps its label onto two lines inside
    a single button, so this is the existing pattern rather than a new one --
    it simply stops treating the translator's break as the only one allowed.

    Returns True when the label was changed. Words are never split and never
    reordered; a single word longer than ``room_px`` is left alone and the
    caller has to make room some other way.
    """
    from PyQt6.QtGui import QFontMetrics
    text = btn.text() or ""
    if not text:
        return False
    fm = QFontMetrics(btn.font())

    def advance(line: str) -> int:
        if btn.font().capitalization() == QFont.Capitalization.AllUppercase:
            line = line.upper()
        return fm.horizontalAdvance(line)

    original_lines = [x for x in text.split("\n") if x.strip()]
    if max(advance(x) for x in original_lines) <= room_px:
        return False
    words = [w for w in text.replace("\n", " ").split(" ") if w]
    if len(words) < 2:
        return False

    def widest(groups):
        return max(advance(" ".join(g)) for g in groups)

    def best_split(n: int):
        """The n-line break that makes the WIDEST line as narrow as possible.

        Greedy filling is what produced "Зберегти як За / замовчуванням" --
        correct width, nonsense break. There are only a handful of words on a
        button, so every break point is tried and the most balanced one wins,
        which is also the one that reads like a person put it there.
        """
        best = None
        cuts = len(words) - 1
        for mask in range(1 << cuts):
            if bin(mask).count("1") != n - 1:
                continue
            groups, cur = [], [words[0]]
            for i in range(cuts):
                if mask >> i & 1:
                    groups.append(cur)
                    cur = []
                cur.append(words[i + 1])
            groups.append(cur)
            w = widest(groups)
            if best is None or w < best[0]:
                best = (w, groups)
        return best

    # Keep the number of lines the label already had if that can be made to
    # fit; only take another line when it genuinely cannot.
    chosen = None
    for n in range(max(len(original_lines), 2), len(words) + 1):
        found = best_split(n)
        if found is None:
            continue
        if found[0] <= room_px:
            chosen = found[1]
            break
        chosen = chosen or found[1]
    if chosen is None:
        return False
    new = "\n".join(" ".join(g) for g in chosen)
    if new == text:
        return False
    btn.setText(new)
    # The full label, unbroken, so a reader who wants it in one piece has it.
    if not btn.toolTip():
        btn.setToolTip(" ".join(words))
    return True


class ReflowRow(QWidget):
    """Groups of widgets on ONE line while the line has room for them, and on
    as many lines as they need when it does not (B8-927).

    Measured on screen at the Measurement Report window's 760 px minimum
    width: German "Messungen eines Profils hinzufügen…", "…entfernen…" and
    "Liste leeren" asked 759 px of a 694 px row, the four action buttons
    857 of 716 (English 719 of 716), and the window's hard minimum let the
    layout squeeze them onto each other: "Ausgewählten Bericht…" under
    "Bericht als PDF speich…". A button never shrinks below the width its
    text asks for here; a group that does not fit starts the next line.

    A GROUP never splits (a check box and its info icon stay together). The
    lines are decided on every resize from the width the row is GIVEN, which
    at a hard window minimum is less than a one-line layout asks for; the
    sizes the layouts above see are then the real lines' own.
    """

    def __init__(self, parent: QWidget | None = None, *,
                 spacing: int = 6, gap: "int | None" = None,
                 line_spacing: int = 6, spread: bool = False,
                 shrink_groups: bool = False) -> None:
        super().__init__(parent)
        self._groups: list[list[QWidget]] = []
        self._spacing = spacing                   # inside a group
        self._gap = spacing if gap is None else max(gap, spacing)
        self._line_spacing = line_spacing
        #: Several groups on one line: the slack goes BETWEEN them, so the
        #: last group ends at the right edge (the Measure tab's two preview
        #: options, B8-1051), instead of after them.
        self._spread = spread
        #: The row's minimum is each group's MINIMUM, not its hint: a group
        #: whose label wraps (`WrappingCheckBox`) may be given less than one
        #: line, so a long language cannot widen the panel the row sits in
        #: (B8-1051). Off for buttons, which never shrink below their text.
        self._shrink_groups = shrink_groups
        self._split_now: "list[list[int]] | None" = None
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(line_spacing)

    def add_group(self, *widgets: QWidget) -> None:
        for w in widgets:
            w.setParent(self)
        self._groups.append(list(widgets))
        self._split_now = None
        self._arrange(self._split(self._room()))

    def _room(self) -> int:
        # before it is shown a widget's width means nothing: one line, and
        # the first resize decides
        return max(self.width(), 1) if self.isVisible() else 1 << 20

    # -- measuring ---------------------------------------------------------
    def _group_width(self, g: list) -> int:
        # the width a layout gives the widget: its hint, or its own minimum
        # where that is larger (an info icon is 22 px fixed and hints 21)
        ws = [max(w.sizeHint().width(), w.minimumWidth())
              for w in g if not w.isHidden()]
        return sum(ws) + self._spacing * max(len(ws) - 1, 0)

    def event(self, ev) -> bool:  # noqa: D401
        # A child's hint changed (a style polished it, a text changed): the
        # widest group and the line breaks may have moved with it.
        if ev.type() == QEvent.Type.LayoutRequest:
            self.updateGeometry()
            self._arrange(self._split(self._room()))
        return super().event(ev)

    def _split(self, width: int) -> "list[list[int]]":
        lines: "list[list[int]]" = []
        used = 0
        for i, g in enumerate(self._groups):
            gw = self._group_width(g)
            if lines and used + self._gap + gw <= width:
                lines[-1].append(i)
                used += self._gap + gw
            else:
                lines.append([i])
                used = gw
        return lines

    def minimumSizeHint(self) -> QSize:  # type: ignore[override]
        """As narrow as the widest GROUP, so a layout above may hand the row
        less than one line needs (and it wraps); as tall as the lines it is
        on now."""
        h = super().minimumSizeHint()
        if self._shrink_groups:
            def width_of(g):
                ws = [max(w.minimumSizeHint().width(), w.minimumWidth())
                      for w in g if not w.isHidden()]
                return sum(ws) + self._spacing * max(len(ws) - 1, 0)
        else:
            width_of = self._group_width
        widest = max((width_of(g) for g in self._groups), default=0)
        return QSize(widest, h.height())

    def lines(self) -> int:
        """How many lines the groups are on now."""
        return len(self._split_now or [])

    # -- placing -----------------------------------------------------------
    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._arrange(self._split(self.width()))

    def _arrange(self, split: "list[list[int]]") -> None:
        if split == self._split_now:
            return
        self._split_now = split
        v = self.layout()
        while v.count():
            item = v.takeAt(0)
            sub = item.layout()
            if sub is not None:
                while sub.count():
                    sub.takeAt(0)
                sub.deleteLater()
        for line in split:
            h = QHBoxLayout()
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(self._spacing)
            for n, gi in enumerate(line):
                if n:
                    h.addSpacing(self._gap - self._spacing)
                    if self._spread:
                        h.addStretch(1)
                for w in self._groups[gi]:
                    h.addWidget(w)
            if not (self._spread and len(line) > 1):
                h.addStretch(1)
            v.addLayout(h)
        self.updateGeometry()


class ElidingCheckBox(QCheckBox):
    """Check box whose LABEL elides instead of being cut off by a fixed width.

    `ElidingLabel`'s contract, on a check box, and for the same reason: the
    expert parameter rows put their name on a check box pinned to the 190 px
    name column, and a name longer than the column was simply sliced at the
    frame with nothing to tell the reader what it said. Measured 2026-09-21 in
    Ukrainian: 22 parameter names over the column, the widest asking 332 px of
    163 (`colprof -S`, "Джерело відображення гами (відчуття + насиченість)").
    A language is allowed to be longer than English; a control that silently
    swallows the difference is not.

    `text()` still returns the FULL string, so callers, tests and the tooltip
    all see the name rather than the ellipsis, exactly as `ElidingLabel` does.
    """

    _SEP = "…"

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        self._full_text = ""
        super().__init__(parent)
        self.setText(text)

    def setText(self, text: str) -> None:  # type: ignore[override]
        self._full_text = text or ""
        self._apply_elision()

    def text(self) -> str:  # type: ignore[override]
        return self._full_text

    def sizeHint(self):  # type: ignore[override]
        """The size the WHOLE name asks for, not the elided one (B8-929).

        Qt measures the text it paints, which is the elided one once a
        narrower width has elided it; a layout asked with that hint could
        never hand the box back the room its name needs. A fixed width
        ignores this, so every caller that pins the width is unchanged."""
        h = super().sizeHint()
        fm = self.fontMetrics()
        extra = (fm.horizontalAdvance(self._full_text)
                 - fm.horizontalAdvance(QCheckBox.text(self)))
        if extra > 0:
            h.setWidth(h.width() + extra)
        return h

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._apply_elision()

    def _room_for_text(self) -> int:
        """The width left after the indicator and its spacing."""
        from PyQt6.QtWidgets import QStyle, QStyleOptionButton
        try:
            opt = QStyleOptionButton()
            opt.initFrom(self)
            box = self.style().subElementRect(
                QStyle.SubElement.SE_CheckBoxContents, opt, self)
            if box.width() > 0:
                return box.width()
        except Exception:      # noqa: BLE001 — sizing must never raise
            pass
        return self.width() - 24

    def _apply_elision(self) -> None:
        full = self._full_text
        avail = self._room_for_text()
        fm = self.fontMetrics()
        if avail <= 0 or fm.horizontalAdvance(full) <= avail:
            super().setText(full)
            if self.toolTip() == full:
                self.setToolTip("")
            return
        super().setText(fm.elidedText(full, Qt.TextElideMode.ElideRight, avail))
        self.setToolTip(full)


def reapply_input_stylesheet(root: QWidget) -> None:
    """Re-apply the per-widget input-bg QSS on every combo/spin descendant.
    Called from MainWindow.apply_theme on every theme switch so the
    hardcoded colour in the existing per-widget stylesheet is refreshed
    for the new theme."""
    qss = _input_bg_qss()
    for cls in (QComboBox, QSpinBox, QDoubleSpinBox):
        for w in root.findChildren(cls):
            w.setStyleSheet(qss)


class CollapsibleGroupBox(QGroupBox):
    """A QGroupBox whose title is clickable to collapse / expand its contents.

    Keeps the native framed look (border + embedded title) so it matches the
    other sections; the title gains a ▸ / ▾ arrow and, when collapsed, the body
    is hidden and the box shrinks to the title.

    Put content on the ``.body`` widget — ``QGridLayout(group.body)`` etc. — not
    on the group itself, so collapsing hides one container and each child keeps
    its own intended visibility (mode logic may hide individual fields) (Knut:
    collapsible Create-Chart sections)."""

    def __init__(self, title: str = "", parent=None, *, collapsed: bool = False):
        super().__init__("", parent)
        self._base_title = title
        self._collapsed = bool(collapsed)
        self._outer = QVBoxLayout(self)
        self._outer.setContentsMargins(0, 0, 0, 0)
        self._outer.setSpacing(0)
        self.body = QWidget(self)
        self._outer.addWidget(self.body)
        # Bold the section title (incl. the arrow) so the header clearly reads as
        # a clickable open/close control (Knut); keep the body at normal weight.
        _tf = self.font()
        _tf.setBold(True)
        self.setFont(_tf)
        _bf = QFont(_tf)
        _bf.setBold(False)
        self.body.setFont(_bf)
        self._render_title()
        self.body.setVisible(not self._collapsed)

    def setTitle(self, title: str) -> None:        # noqa: N802 (Qt override)
        self._base_title = title
        self._render_title()

    def _render_title(self) -> None:
        # Bigger, filled triangles (▶ / ▼) read far more clearly as an open/close
        # affordance than the small ▸ / ▾ (Knut). A trailing space sets them off.
        super().setTitle(("▶  " if self._collapsed else "▼  ") + self._base_title)

    def title(self) -> str:                        # noqa: N802 (Qt override)
        return self._base_title

    def _title_band(self) -> int:
        return self.fontMetrics().height() + 10

    def is_collapsed(self) -> bool:
        return self._collapsed

    def set_collapsed(self, collapsed: bool) -> None:
        self._collapsed = bool(collapsed)
        self._render_title()
        self.body.setVisible(not self._collapsed)
        # Drop the box frame while collapsed so only the ▸ title line shows
        # (no empty bordered box); restore the frame when expanded (Knut).
        self.setFlat(self._collapsed)
        self.updateGeometry()

    def toggle(self) -> None:
        self.set_collapsed(not self._collapsed)

    def mousePressEvent(self, event) -> None:      # noqa: N802 (Qt override)
        if event.button() == Qt.MouseButton.LeftButton \
                and event.position().y() <= self._title_band():
            self.toggle()
            event.accept()
            return
        super().mousePressEvent(event)


def _apply_groupbox_surface(gb: QGroupBox) -> None:
    """Paint the GroupBox surface via QPalette + autoFillBackground instead
    of QSS. The QSS rule `QGroupBox { background: ... }` causes Qt's
    QStyleSheetStyle to propagate the colour into descendants' palette
    roles (including QPalette.Base), which makes QComboBox / QSpinBox
    bodies render the same surface colour as the section. Setting only
    palette.Window via setPalette() does not contaminate descendants'
    Base role, so inputs stay white per their own QSS rule."""
    # WHICH THEME, not how light the window happens to be. Asked app-wide — a
    # group box wears whatever the application is set to.
    #
    # A TABLE, NOT A YES/NO. `is_light()` had room for one appearance with a
    # raised group-box surface and the light theme was it, so Neutral fell into
    # the "no surface" branch — and worse than flat: measured in the running
    # app, its group boxes came out at the LIGHT theme's cream `#f7f4ef`,
    # 250,000 non-neutral pixels across the five tabs and the single largest
    # source of colour left in the window. (The reset in the else branch does
    # run and does set the inherited grey; QStyleSheetStyle then restores the
    # palette it cached when the box was first polished, under Light, and
    # autoFillBackground is beside the point because a QSS-styled widget paints
    # its own background from the palette.) Naming the colour explicitly for
    # every appearance that has one settles it, and the Stacked surface logic
    # the handoff specifies — panel L* 93, raised surface L* 97 — is then
    # actually delivered instead of only declared.
    from ui.theme import active_mode
    from ui.neutral_styles import NM_BG_SURFACE
    # LIGHT HAS NONE (the owner, 30 December 2026, 4.3.138). Its cream also
    # filled the strip above the border, behind the heading, and it only showed
    # after a look switch: at first polish the style sheet took it away again.
    surface = {"neutral": NM_BG_SURFACE}.get(active_mode())
    if surface is not None:
        gb.setAutoFillBackground(True)
        pal = gb.palette()
        pal.setColor(QPalette.ColorRole.Window, QColor(surface))
        gb.setPalette(pal)
    else:
        gb.setAutoFillBackground(False)
        gb.setPalette(QPalette())  # revert to inherited


class GroupBoxSurfaceFilter(QObject):
    """Installs on QApplication. Whenever a QGroupBox is polished, applies
    the look's surface colour, if it has one, via setPalette + autoFillBackground so the
    QSS rule for QGroupBox can stay background-less and not contaminate
    descendant input widgets' palette.Base."""

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Polish and isinstance(obj, QGroupBox):
            _apply_groupbox_surface(obj)
        return False


class TooltipWrapFilter(QObject):
    """Installs on QApplication. Forces every native tooltip (Qt's private
    ``QTipLabel``) to word-wrap at a sane maximum width, so a long tooltip — in
    any language — never runs off the right edge of the screen (Knut, #70).

    Qt does not word-wrap plain-text tooltips on every platform (notably
    Windows, where Knut saw them reach far past the screen edge), so we enable
    wrapping and cap the width on the transient label as it is polished, before
    it is shown and sized. The label then re-flows to multiple lines on its own.
    """

    MAX_W = 460   # px — a comfortable reading measure; text re-flows to fit
    #: Qt's own "no maximum" value (QWIDGETSIZE_MAX), which PyQt does not export.
    _RESET_MAX = 16777215

    #: the text a tooltip label was last fitted for (a dynamic property)
    _FIT_TEXT = "_chromiq_fitted_text"

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        t = event.type()
        if t not in (QEvent.Type.Polish, QEvent.Type.Show, QEvent.Type.Move):
            return False
        if not (obj.metaObject().className() == "QTipLabel"
                and isinstance(obj, QLabel)):
            return False
        if t == QEvent.Type.Move:
            # **A TOOLTIP REUSED WHILE SHOWN GETS NO Show.** Pointing from one
            # widget straight to the next, Qt puts the new text into the label
            # that is still on screen and only moves it, so the box kept the
            # previous tooltip's fixed size: from the neighbour check's long
            # help to a buffer field it stood 565 px tall around four lines
            # (beta 15 text pass, measured on screen). The move is the one
            # event that reuse sends; refit when the text is not the one the
            # box was fitted for (its own re-anchoring move then does nothing).
            if obj.property(self._FIT_TEXT) == obj.text():
                return False
        self.fit(obj)
        return False

    def fit(self, obj: QLabel) -> None:
        """Wrap and size one tooltip label for the text it is about to show.

        **Qt reuses a single ``QTipLabel`` for every tooltip**, so this must
        start by undoing whatever the previous tooltip left behind. Without
        that reset, a fixed size set for a long tooltip stayed on the label and
        the next one was shown in the old box — too small for a longer text
        (clipped) or far too large for a shorter one (a mostly empty box), and
        hovering back and forth appeared to fix and re-break it at random
        (Knut, #130 2026-07-26).
        """
        obj.setProperty(self._FIT_TEXT, obj.text())
        # ---- reset: no state may carry over from the previous tooltip -------
        obj.setWordWrap(False)
        obj.setMinimumSize(0, 0)
        obj.setMaximumSize(self._RESET_MAX, self._RESET_MAX)

        fm = obj.fontMetrics()
        # Widest existing line (tooltips may already carry manual newlines).
        longest = max(
            (fm.horizontalAdvance(s) for s in obj.text().split("\n")),
            default=0,
        )
        m = obj.contentsMargins()
        pad = m.left() + m.right() + 2 * obj.margin() + 8
        if longest + pad > self.MAX_W:
            obj.setWordWrap(True)
            # heightForWidth gives the true wrapped height; pin both so
            # QToolTip's own resize(sizeHint()) can't clip it back to one
            # line (its sizeHint ignores the wrap on a transient label).
            h = obj.heightForWidth(self.MAX_W)
            if h > 0:
                obj.setFixedSize(self.MAX_W, h)
                # QToolTip already positioned the label using its huge
                # pre-wrap width, so a very wide tooltip got shoved to the
                # screen's left edge. Re-anchor the now-narrow box near the
                # cursor, clamped on-screen, so it appears where the mouse is.
                self._reanchor(obj, self.MAX_W, h)
        else:
            # Short enough for one line: let it take exactly that, in case the
            # label is still carrying the previous tooltip's larger geometry.
            obj.adjustSize()

    @staticmethod
    def _reanchor(obj: QLabel, w: int, h: int) -> None:
        from PyQt6.QtGui import QCursor, QGuiApplication
        cpos = QCursor.pos()
        screen = QGuiApplication.screenAt(cpos) or QGuiApplication.primaryScreen()
        if screen is None:
            return
        geo = screen.availableGeometry()
        x = cpos.x() + 14
        y = cpos.y() + 20
        if x + w > geo.right():
            x = cpos.x() - w - 4
        if y + h > geo.bottom():
            y = cpos.y() - h - 6
        x = min(max(x, geo.left()), geo.right() - w)
        y = min(max(y, geo.top()), geo.bottom() - h)
        obj.move(x, y)


class CompositeAppFilter(QObject):
    """The four app-wide filters as one installed object.

    Qt dispatches an application event filter to EVERY installed filter for
    EVERY event, in reverse install order, and the dispatch itself is the cost:
    ~993,000 calls per launch, of which ~1074 ms is the crossing into Python
    rather than any work the filters do. One object doing the same four things
    in the same order removes that, measured at ~1 s of a 5 s launch.

    Safe to compose because each of the four returns False unconditionally and
    none consumes an event — verified individually, and pinned by the tests.
    (One exception: Quit on a Mac over an open window, `core.macos_quit`.)
    **Order is reverse install order** (DialogFocus, TooltipWrap, GroupBoxSurface,
    ButtonFont): Qt calls the most recently installed filter first, and three of
    the four fire on a tooltip's Show, so getting this backwards is observable.

    `CHROMIQ_SEPARATE_FILTERS=1` restores the four separate installs — the escape
    hatch for a build already in someone's hands, because the failure mode this
    could have (a control that stops being restyled) may only show up on a
    platform none of the measurements covered.
    """

    #: The only event types any of the four acts on. Everything else returns
    #: immediately, which is most of the million dispatches.
    _INTERESTING = frozenset({QEvent.Type.Polish, QEvent.Type.Show,
                              QEvent.Type.StyleChange,
                              # a tooltip reused while shown (TooltipWrapFilter)
                              QEvent.Type.Move})

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        # Built in reverse install order, so index 0 runs first.
        self._filters = (DialogFocusFilter(self), TooltipWrapFilter(self),
                         GroupBoxSurfaceFilter(self), ButtonFontFilter(self))

    #: Letters as they are typed (`ui.font_features.keep_widget_typed`):
    #: whenever a widget's font is decided, and only then.
    _FONT_DECIDED = (QEvent.Type.Polish, QEvent.Type.FontChange)

    def eventFilter(self, obj, event):  # noqa: N802 — Qt's name
        t = event.type()
        if t in self._FONT_DECIDED:
            from ui.font_features import keep_widget_typed
            keep_widget_typed(obj)
        if t == QEvent.Type.Hide:
            # A4 (4.3.50): a question window's answer, for the app log. Only
            # the dialog filter cares; the other three never act on a Hide.
            self._filters[0].eventFilter(obj, event)
            return False
        if t not in self._INTERESTING:
            if t == QEvent.Type.DeferredDelete:
                forget_sheet_of_unshown(obj)
                return False
            if t in DialogFocusFilter.FOR_QUITTING:
                return self._filters[0].eventFilter(obj, event)
            return False
        for f in self._filters:
            f.eventFilter(obj, event)
        return False


def forget_sheet_of_unshown(obj) -> None:
    """Called just before *obj* is deleted: Qt forgets its style sheet too.

    Qt keeps a window's parsed style sheet by the window's ADDRESS, and only a
    window that was polished (shown, as a rule) takes its entry with it. One
    that got a sheet and was measured but never shown leaves the entry behind,
    and the next window at that address, which is likely to be the very next
    one, paints its buttons with the sheet of the window that is gone
    (4.3.146). Polishing it now changes nothing anybody can see."""
    try:
        if (isinstance(obj, QWidget)
                and not obj.testAttribute(Qt.WidgetAttribute.WA_WState_Polished)
                and (obj.isWindow() or obj.styleSheet())):
            obj.ensurePolished()
    except RuntimeError:         # half gone already
        pass


def _log_modal_window_shown(w) -> None:
    """One INFO line naming a modal window as it opens. Never raises."""
    try:
        _log.info("modal window shown: %s %r", type(w).__name__,
                  w.windowTitle())
    except Exception:      # noqa: BLE001 — a log line is never worth a crash
        pass


class DialogFocusFilter(QObject):
    """Installs on QApplication. When any top-level window (a dialog) is shown,
    Qt hands the initial focus to its first focusable child — often a button, or
    the dialog's auto-default button. The space bar would then activate it even
    though the user never tabbed there (Knut: it opened file pickers, saved
    defaults, popped tooltips). This drops that stray focus off the button for
    EVERY dialog at once — the Tools, Settings, Soft-proof, Profile Info,
    device-link, scanner-target, editor, … — so no per-dialog change is needed.
    Input fields keep their focus; a default button still answers Enter."""

    #: Nobody else needs these: `core.macos_quit`.
    FOR_QUITTING = TOUCHES | {QEvent.Type.Quit}

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if event.type() in self.FOR_QUITTING:
            if event.type() == QEvent.Type.Quit:
                return (obj is QApplication.instance()
                        and quit_over_windows(event))
            note_touch(obj, event)
            return False
        if (event.type() == QEvent.Type.Show
                and isinstance(obj, QWidget) and obj.isWindow()):
            # NAME EVERY MODAL WINDOW IN THE LOG (Knut, #182 5973449121).
            # While one is open, Qt drops a click on the main window's close
            # button without a trace, so "ChromIQ would not close" left a log
            # that said nothing. Now it says which window was in the way.
            if obj.isModal():
                _log_modal_window_shown(obj)
                let_quit_through(obj)
            # A4 (4.3.50): the question and, at its Hide, the answer given
            _question_window_shown(obj)
            defer_clear_button_focus(obj)
            # K44: the default button is FILLED, so it must stop following the
            # focus (QDialog autoDefault). Queued AFTER the clears above, so no
            # button holds a focus-borrowed default when it runs, and once more
            # after the last one for buttons a window adds as it settles.
            defer_freeze_default(obj)
        elif (event.type() == QEvent.Type.Hide
              and getattr(obj, "_cq_question_t0", None) is not None):
            _question_window_hidden(obj)
        return False


def _question_window_shown(w) -> None:
    try:
        from core.question_log import window_shown
        window_shown(w)
    except Exception:      # noqa: BLE001 - a log line is never worth a crash
        pass


def _question_window_hidden(w) -> None:
    try:
        from core.question_log import window_hidden
        window_hidden(w)
    except Exception:      # noqa: BLE001
        pass


def defer_freeze_default(win: QWidget) -> None:
    """Mark *win*'s safe buttons now (:func:`ui.default_button.mark_safe_buttons`)
    and run :func:`ui.default_button.freeze_default` once the shown window has
    settled its default (after Qt's own pick and the focus clears). Only a
    QDialog has a default button, so nothing else is touched."""
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QDialog
    if not isinstance(win, QDialog):
        return
    from PyQt6 import sip as _sip

    from ui.default_button import (freeze_default, guard_destructive_focus,
                                   mark_safe_buttons)
    mark_safe_buttons(win)
    # B8-1181: the focus never starts on a destructive button (Space).
    guard_destructive_focus(win)

    def _run() -> None:
        if not _sip.isdeleted(win) and win.isVisible():
            mark_safe_buttons(win)
            freeze_default(win)
            guard_destructive_focus(win)
    for _delay in (0, 160):
        QTimer.singleShot(_delay, _run)


def reapply_groupbox_surface(root: QWidget) -> None:
    """Walk every QGroupBox descendant of `root` and re-apply the surface
    colour. Called from MainWindow.apply_theme on every theme switch
    because Polish only fires once per widget."""
    for gb in root.findChildren(QGroupBox):
        _apply_groupbox_surface(gb)


def icc_profile_paths() -> list[str]:
    """Common OS-level ICC/ICM profile directories for file-dialog sidebars."""
    import os
    import sys
    home = Path.home()
    if sys.platform == "darwin":
        return [
            "/Library/ColorSync/Profiles",
            "/System/Library/ColorSync/Profiles",
            str(home / "Library/ColorSync/Profiles"),
        ]
    if sys.platform.startswith("win"):
        # Honour %SystemRoot% — Windows is not always installed on C:.
        win = os.environ.get("SystemRoot", r"C:\Windows")
        paths = [str(Path(win) / "System32" / "spool" / "drivers" / "color")]
        local = os.environ.get("LOCALAPPDATA", "")
        if local:
            paths.append(str(Path(local) / "Microsoft" / "Windows" / "Color"))
        return paths
    return [
        "/usr/share/color/icc",
        "/usr/local/share/color/icc",
        str(home / ".local/share/icc"),   # modern XDG per-user dir (colord/GNOME)
        str(home / ".color/icc"),         # older Argyll/oyranos convention
    ]


def chromiq_root_dir() -> Path:
    """The ChromIQ working folder — the custom one when the user set one.

    ONE definition. `_sidebar_urls` below hard-coded ``Path.home() / "ChromIQ"``
    while `FileManager.root_dir` computed the same thing a second way, so the
    two disagreed the moment "custom output path" was set: the sidebar offered
    ~/ChromIQ while every file the app wrote went somewhere else.
    """
    from core.settings import AppSettings

    try:
        custom = AppSettings().get("custom_output_path", "")
    except Exception:      # noqa: BLE001 — a file dialog is never worth a crash
        custom = ""
    return Path(custom) if custom else default_output_root()


def _is_dir_safe(path: Path) -> bool:
    """`is_dir()` that cannot raise on an unmounted or unreadable path."""
    try:
        return path.is_dir()
    except OSError:
        return False


def _documents_dir() -> str:
    """The OS's own place for documents, for files that are NOT project data.

    A help-card PDF or a translation spreadsheet describes the app rather than
    a project, so it does not belong among `runs/` and `cal/` in the ChromIQ
    folder — but a bare home folder is nobody's filing cabinet either. The
    codebase already had this idiom for images (`softproof_dialog` uses
    `PicturesLocation`); this is the same thing for documents.
    """
    from PyQt6.QtCore import QStandardPaths

    loc = QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.DocumentsLocation)
    return loc if loc and _is_dir_safe(Path(loc)) else str(Path.home())


def _default_start_dir(extra_path: str = "") -> str:
    """Where a ChromIQ browse starts when the caller does not say.

    NOT the home folder. Everything ChromIQ makes — charts, .ti2, .ti3, the
    finished ICC — lives under the working folder, so that is where a browse
    begins. Knut reported it against "Open Chart File (.ti2)"; driven, EIGHT of
    the nine file dialogs opened in $HOME and only Open Project was right.
    Home remains the last resort, for a first launch where the working folder
    does not exist yet.
    """
    for cand in (Path(extra_path) if extra_path else None, chromiq_root_dir()):
        if cand is not None:
            try:
                if cand.is_dir():
                    return str(cand)
            except OSError:                     # unreadable / unmounted path
                continue
    return str(Path.home())


def _sidebar_urls(extra_path: str = "", extra_paths: tuple | list = ()) -> list[QUrl]:
    # OS-correct, localized standard folders (Windows known-folders, localized
    # names on macOS/Linux) — Desktop, Images, Downloads, Documents — rather than
    # hard-coded English paths under home.
    from PyQt6.QtCore import QStandardPaths
    SL = QStandardPaths.StandardLocation
    candidates: list[Path] = []
    for loc in (SL.DesktopLocation, SL.PicturesLocation,
                SL.DownloadLocation, SL.DocumentsLocation):
        p = QStandardPaths.writableLocation(loc)
        if p:
            candidates.append(Path(p))
    candidates.append(chromiq_root_dir())        # the app's working folder
    if extra_path:
        candidates.append(Path(extra_path))
    for p in extra_paths:
        if p:
            candidates.append(Path(p))
    # De-dupe while keeping order, then drop any that don't exist.
    seen, urls = set(), []
    for p in candidates:
        s = str(p)
        if s not in seen and p.exists():
            seen.add(s)
            urls.append(QUrl.fromLocalFile(s))
    return urls


_NAV_BUTTONS = {
    "backButton":     QStyle.StandardPixmap.SP_ArrowBack,
    "forwardButton":  QStyle.StandardPixmap.SP_ArrowForward,
    "toParentButton": QStyle.StandardPixmap.SP_FileDialogToParent,
}

# Arrow drawn at _NAV_ARROW_SIZE, centred inside a _NAV_BTN_SIZE canvas.
# Qt places the canvas icon at top-left of the button, so centering is
# baked into the transparent padding of the canvas image.
_NAV_BTN_SIZE   = QSize(28, 28)
_NAV_ARROW_SIZE = QSize(16, 16)


def _nav_icon(icon: QIcon, color: QColor) -> QIcon:
    """Recolor icon and centre it on a transparent canvas matching button size."""
    raw = icon.pixmap(_NAV_ARROW_SIZE)
    # recolor
    colored = QPixmap(raw.size())
    colored.fill(Qt.GlobalColor.transparent)
    p = QPainter(colored)
    p.drawPixmap(0, 0, raw)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    p.fillRect(colored.rect(), color)
    p.end()
    # centre on canvas
    canvas = QPixmap(_NAV_BTN_SIZE)
    canvas.fill(Qt.GlobalColor.transparent)
    p = QPainter(canvas)
    x = (_NAV_BTN_SIZE.width()  - _NAV_ARROW_SIZE.width())  // 2
    y = (_NAV_BTN_SIZE.height() - _NAV_ARROW_SIZE.height()) // 2
    p.drawPixmap(x, y, colored)
    p.end()
    return QIcon(canvas)


def nav_arrow_ink(dlg: QFileDialog) -> QColor:
    """The colour the file dialog's back / forward / up arrows are painted in.

    **THE DIALOG'S OWN ``ButtonText``, not a per-appearance literal.** This used
    to read::

        mode = resolve_mode(AppSettings().get("appearance", "auto"))
        arrow_color = QColor("#1C1B18" if mode == APPEARANCE_LIGHT else "#e0e0e0")

    — the two-answer fold :func:`ui.theme.by_mode` exists to replace. Neutral is
    not Light, so it took the *dark* branch and painted ``#e0e0e0`` arrows on
    Neutral's ``#e2e2e2`` toolbar: **1.03:1**, three ghosts where the navigation
    should be (Basti, 2026-09-05). Hover was 1.14:1 and pressed 1.18:1, so there
    was no state in which they came back.

    A palette role cannot make that mistake. Every appearance already declares
    the ink it wants on its own buttons — ``LM_TEXT_MAIN``, ``TEXT_MAIN``,
    ``NM_TEXT_MAIN`` — and a fourth appearance is right on the day it is added
    without an edit here. It is also why the answer is not a hard-coded black:
    Neutral's ButtonText is ``NM_TEXT_MAIN`` (``#101010``), which is hueless
    because Neutral's whole token table is, and Dark's is light ink because
    Dark's ground is dark.

    Only the *enabled* icon is set. Qt derives the disabled one from it
    (``QCommonStyle::generatedIconPixmap``), which keeps the disabled arrows
    reading as disabled rather than as a second colour we would have to keep in
    step with three palettes.
    """
    return dlg.palette().color(QPalette.ColorGroup.Active,
                               QPalette.ColorRole.ButtonText)


def _style_file_dialog_toolbar(dlg: QFileDialog) -> None:
    arrow_color = nav_arrow_ink(dlg)
    style = dlg.style()
    for name, sp in _NAV_BUTTONS.items():
        btn = dlg.findChild(QToolButton, name)
        if btn:
            btn.setIcon(_nav_icon(style.standardIcon(sp), arrow_color))
            btn.setIconSize(_NAV_BTN_SIZE)
            btn.setFixedSize(_NAV_BTN_SIZE)
            btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
    grip = dlg.findChild(QSizeGrip)
    if grip:
        grip.hide()


def _prefer_native_dialogs() -> bool:
    """User preference: use the OS-native file dialogs instead of ChromIQ's
    themed one (Settings → Behaviour). Native is much faster to populate on
    Windows, but — being the OS's own dialog — it can't carry our custom sidebar
    shortcuts or the injected image-preview pane, so those are skipped when on."""
    try:
        from core.settings import AppSettings
        return bool(AppSettings().get("use_native_file_dialogs", False))
    except Exception:
        return False


def open_file_dialog(
    parent: QWidget,
    title: str,
    name_filter: str = "",
    start_dir: str = "",
    extra_path: str = "",
    extra_paths: tuple | list = (),
    preview: bool = False,
    declutter_settings=None,
) -> str:
    """Open a Qt file dialog with sidebar shortcuts and proper file-type filtering.

    Non-matching files are hidden when name_filter is set. When ``preview`` is
    True, an image thumbnail of the highlighted file is shown beside the list
    (for picking images). With the native-dialogs setting on, the OS dialog is
    used instead (its own Quick Access + preview pane; our custom sidebar and
    preview don't apply).

    When ``declutter_settings`` is an AppSettings, the picked file's folder is
    tidied into the v2 sub-folder layout before returning (#36, Knut), so a load
    button opening a legacy flat project neatens it first. No-op when the
    ``declutter_on_load`` preference is off or nothing matches.

    Returns the selected file path, or an empty string if cancelled.
    """
    native = _prefer_native_dialogs()
    dlg = QFileDialog(parent, title, start_dir or _default_start_dir(extra_path))
    if not native:
        dlg.setOption(QFileDialog.Option.DontUseNativeDialog)
        _style_file_dialog_toolbar(dlg)
    dlg.setFileMode(QFileDialog.FileMode.ExistingFile)
    if name_filter:
        dlg.setNameFilter(name_filter)
    if not native:
        # ALWAYS, even with no extensions to match on: the proxy is what
        # decides the ORDER (see `NameOrderProxy`), and the order must not
        # depend on whether the caller's filter happened to contain a `*.`.
        dlg.setProxyModel(
            _ExtensionFilterProxy(_parse_extensions(name_filter) if name_filter
                                  else [], dlg))
        dlg.setSidebarUrls(_sidebar_urls(extra_path, extra_paths))
        _open_up_sidebar(dlg)
        if preview:
            _attach_image_preview(dlg)
    if dlg.exec() == QFileDialog.DialogCode.Accepted:
        files = dlg.selectedFiles()
        picked = files[0] if files else ""
        if picked and declutter_settings is not None:
            from core.file_manager import maybe_declutter_on_load
            maybe_declutter_on_load(picked, declutter_settings)
        return picked
    return ""


def _open_up_sidebar(dlg: "QFileDialog") -> None:
    """Give the non-native file dialog's sidebar room to breathe: Qt's
    default splitter leaves the shortcuts column so narrow that the location
    names are cut off and every dialog needs a manual resize first (Basti).
    Widens the sidebar to a readable width and gives the whole dialog a
    comfortable default size, while the user can still drag both."""
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QSplitter
    if dlg.width() < 900:
        dlg.resize(980, max(dlg.height(), 620))

    def _apply() -> None:
        sp = dlg.findChild(QSplitter)
        if sp is not None and sp.count() >= 2:
            side = 230
            sp.setSizes([side, max(dlg.width() - side, 400)])

    # The splitter only takes real sizes once the dialog has laid itself
    # out — exec() runs the event loop, so a zero-timer lands right after
    # the dialog appears.
    QTimer.singleShot(0, _apply)


def _attach_image_preview(dlg: "QFileDialog") -> None:
    """Add a live image-thumbnail pane to a non-native QFileDialog.

    QFileDialog's body is a QGridLayout; we drop a preview label into the column
    to the right of the file list and refresh it on ``currentChanged``. Loading
    is done lazily off the highlighted path (a QPixmap of the whole file) and
    scaled down — fine for the modest sizes a user browses one at a time.
    """
    from PyQt6.QtGui import QPixmap
    from PyQt6.QtWidgets import QGridLayout, QLabel
    layout = dlg.layout()
    if not isinstance(layout, QGridLayout):
        return
    holder = QLabel(dlg)
    holder.setObjectName("imagePreview")
    # Fixed width so the preview doesn't eat the extra width — that goes to the
    # file list, which is what should grow when the dialog is widened.
    holder.setFixedWidth(300)
    holder.setMinimumHeight(260)
    holder.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
    holder.setAlignment(Qt.AlignmentFlag.AlignCenter)
    holder.setText(tr("No preview"))
    holder.setStyleSheet(
        "QLabel#imagePreview { border: 1px solid palette(mid); color: palette(mid);"
        " background: palette(base); border-radius: 4px; }")   # like a group box
    # Span the file-list rows on the far right.
    layout.addWidget(holder, 1, layout.columnCount(), layout.rowCount() - 1, 1)
    # Only widen — the file list is roomy alongside the fixed-width preview;
    # keep the standard file-dialog height (don't force it taller).
    dlg.setMinimumWidth(1000)
    dlg.resize(1280, dlg.height())

    def _show(path: str) -> None:
        if path and Path(path).is_file():
            pm = QPixmap(path)
            if not pm.isNull():
                holder.setPixmap(pm.scaled(
                    holder.size(), Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation))
                return
        holder.setPixmap(QPixmap())
        holder.setText(tr("No preview"))

    dlg.currentChanged.connect(_show)


def open_files_dialog(
    parent: QWidget,
    title: str,
    name_filter: str = "",
    start_dir: str = "",
    extra_path: str = "",
    extra_paths: tuple | list = (),
    preview: bool = False,
    declutter_settings=None,
) -> list[str]:
    """Multi-file variant of :func:`open_file_dialog`.

    Shares the same OS-correct sidebar shortcuts; when ``preview`` is True an
    image thumbnail of the highlighted file is shown beside the list (for
    picking images). ``declutter_settings`` tidies the picked files' folder into
    the v2 layout before returning (#36). Returns the list of selected paths, or
    an empty list if cancelled.
    """
    native = _prefer_native_dialogs()
    dlg = QFileDialog(parent, title, start_dir or _default_start_dir(extra_path))
    if not native:
        dlg.setOption(QFileDialog.Option.DontUseNativeDialog)
        _style_file_dialog_toolbar(dlg)
    dlg.setFileMode(QFileDialog.FileMode.ExistingFiles)
    if name_filter:
        dlg.setNameFilter(name_filter)
    if not native:
        # ALWAYS, even with no extensions to match on: the proxy is what
        # decides the ORDER (see `NameOrderProxy`), and the order must not
        # depend on whether the caller's filter happened to contain a `*.`.
        dlg.setProxyModel(
            _ExtensionFilterProxy(_parse_extensions(name_filter) if name_filter
                                  else [], dlg))
        dlg.setSidebarUrls(_sidebar_urls(extra_path, extra_paths))
        _open_up_sidebar(dlg)
        if preview:
            _attach_image_preview(dlg)
    if dlg.exec() == QFileDialog.DialogCode.Accepted:
        picked = list(dlg.selectedFiles())
        if picked and declutter_settings is not None:
            from core.file_manager import maybe_declutter_on_load
            maybe_declutter_on_load(picked[0], declutter_settings)
        return picked
    return []


def save_file_dialog(
    parent: QWidget,
    title: str,
    name_filter: str = "",
    start_path: str = "",
    extra_path: str = "",
    extra_paths: tuple | list = (),
) -> str:
    """Open a Qt **save** file dialog with sidebar shortcuts.

    ``start_path`` may be a directory or a full path with a default
    filename — if it points at an existing directory the dialog opens
    there, otherwise it pre-selects the file inside its parent dir.
    Returns the chosen path, or an empty string if cancelled.
    """
    # A START FOLDER THAT DOES NOT EXIST IS NOT A START FOLDER. Callers hand in
    # a suggested full path; `p.parent` was passed straight to QFileDialog with
    # no existence check, so a caller naming a folder nothing ever creates —
    # the spot-read dialog's `~/spot-readings/` is the one in the tree — landed
    # the user somewhere the platform chose. Fall back deliberately instead.
    #
    # AND THE FOLDER IS NOT THE PARENT WIDGET. The line below used to be
    # `parent = p.parent`, which overwrote this function's own `parent`
    # argument with a `Path` — so `QFileDialog(parent, …)` raised
    # `TypeError: argument 1 has unexpected type 'PosixPath'` for EVERY caller
    # that suggests a file name rather than a folder, which is all twelve of
    # them. Every "Save as…" in the app was dead from 4.1.3-beta.16 until Knut
    # reported it against the help card's PDF (2026-08-27). The local is named
    # apart from the argument now, and `tests/test_native_file_dialogs.py`
    # asserts the dialog's parent is the widget it was given.
    p = Path(start_path) if start_path else None
    if p is not None and p.is_dir():
        start_dir, default_name = str(p), ""
    elif p is not None:
        parent_dir = p.parent
        start_dir = str(parent_dir) if _is_dir_safe(parent_dir) else _documents_dir()
        default_name = p.name
    else:
        start_dir, default_name = _documents_dir(), ""
    native = _prefer_native_dialogs()
    dlg = QFileDialog(parent, title, start_dir)
    if not native:
        dlg.setOption(QFileDialog.Option.DontUseNativeDialog)
        _style_file_dialog_toolbar(dlg)
    dlg.setFileMode(QFileDialog.FileMode.AnyFile)
    dlg.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
    if name_filter:
        dlg.setNameFilter(name_filter)
    if not native:
        # Ordering only — Qt's own name filtering happens in the source
        # QFileSystemModel and still applies. A Save dialog listed names in a
        # different order from an Open dialog until this was added.
        dlg.setProxyModel(NameOrderProxy(dlg))
    if default_name:
        # THE WHOLE PATH, NOT THE BARE NAME. `selectFile` with a name alone
        # leaves the directory to the dialog, and the macOS native save panel
        # keeps its own last-used folder: Knut, 2026-09-13, on Save report as
        # PDF: *"opens a file window that does not open in the currently open
        # project, for the selected run, and for the correct level in the
        # folder structure according to the rules set for where reports are
        # saved."* Measured here: the caller's `start_path` was correct and
        # inside the project all along, so the location was being lost between
        # this function and the panel.
        #
        # An absolute path sets both the folder and the name, on the native
        # and the Qt dialog alike. `start_dir` is still set on the constructor
        # above, so the fall-back for a folder that does not exist is
        # unchanged: `p.parent` was checked there and this only re-states the
        # same place when it was good.
        dlg.selectFile(str(p) if _is_dir_safe(p.parent) else default_name)
    if not native:
        dlg.setSidebarUrls(_sidebar_urls(extra_path, extra_paths))
        _open_up_sidebar(dlg)
    if dlg.exec() == QFileDialog.DialogCode.Accepted:
        files = dlg.selectedFiles()
        return files[0] if files else ""
    return ""


def open_dir_dialog(
    parent: QWidget,
    title: str,
    start_dir: str = "",
    extra_path: str = "",
) -> str:
    """Open a Qt directory dialog with sidebar shortcuts.

    Returns the selected directory path, or an empty string if cancelled.
    """
    native = _prefer_native_dialogs()
    dlg = QFileDialog(parent, title, start_dir or _default_start_dir(extra_path))
    dlg.setOption(QFileDialog.Option.ShowDirsOnly, True)
    dlg.setFileMode(QFileDialog.FileMode.Directory)
    if not native:
        dlg.setOption(QFileDialog.Option.DontUseNativeDialog, True)
        _style_file_dialog_toolbar(dlg)
        dlg.setProxyModel(NameOrderProxy(dlg))
        import sys as _sys
        urls = _sidebar_urls(extra_path)
        if _sys.platform == "darwin":
            urls.append(QUrl.fromLocalFile("/Applications"))
        dlg.setSidebarUrls(urls)
        _open_up_sidebar(dlg)
    if dlg.exec() == QFileDialog.DialogCode.Accepted:
        dirs = dlg.selectedFiles()
        return dirs[0] if dirs else ""
    return ""


#: How strongly a tab-coloured folder glyph shows on a greyed button (B8-1405).
DISABLED_ICON_OPACITY = 0.4


def faded_pixmap(src: QPixmap, opacity: float) -> QPixmap:
    """*src* drawn at *opacity*, same size and device pixel ratio."""
    from PyQt6.QtGui import QPainter
    out = QPixmap(src.size())
    out.setDevicePixelRatio(src.devicePixelRatio())
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setOpacity(opacity)
    p.drawPixmap(0, 0, src)
    p.end()
    return out


def load_folder_icon(name: str) -> QIcon:
    """Load a colored folder icon from assets/folder/<name>.png.

    For the plain "folder" icon (used in the Preferences dialog), if the
    active palette is light, take the same PNG and re-tint every
    non-transparent pixel to #22211f so the shape stays identical to the
    coloured variants — just in a dark hue that reads on the warm-white
    Preferences background. The tab-specific coloured variants
    (folder_build, folder_print, …) are kept as-is since their hues
    already read on either background.

    **Under Neutral every variant is recoloured to ACTION**, by the same
    SourceIn trick. The five tab-coded PNGs are one hue of line art each, so
    repainting the alpha mask gives exactly what the handoff asks for — the ten
    baked-hue files collapsing to one set — without shipping a sixth file or
    waiting for the assets job. Light and Dark still get the PNG as drawn.

    Falls back to the OS system folder icon if no asset is found.
    """
    from core.resource_path import resource_path
    from PyQt6.QtGui import QGuiApplication

    dpr  = QGuiApplication.primaryScreen().devicePixelRatio()
    phys = round(20 * dpr)

    src = resource_path(f"assets/folder/{name}.png")
    src_px = QPixmap(str(src))
    if not src_px.isNull():
        scaled = src_px.scaled(phys, phys,
                               Qt.AspectRatioMode.KeepAspectRatio,
                               Qt.TransformationMode.SmoothTransformation)
        # Light-theme: recolour the bare "folder" icon to #22211f. Compose
        # the new colour using SourceIn so the icon's existing alpha mask
        # (the line work) is preserved exactly — every line that was
        # rendered in the dark PNG is repainted in the new colour.
        from ui.theme import APPEARANCE_NEUTRAL, active_mode
        if (name == "folder" and _has_light_ground()) \
                or active_mode() == APPEARANCE_NEUTRAL:
            from PyQt6.QtGui import QImage, QPainter
            img = scaled.toImage().convertToFormat(
                QImage.Format.Format_ARGB32_Premultiplied
            )
            painter = QPainter(img)
            painter.setCompositionMode(
                QPainter.CompositionMode.CompositionMode_SourceIn
            )
            painter.fillRect(img.rect(), QColor(_dark_glyph_ink()))
            painter.end()
            recoloured = QPixmap.fromImage(img)
            recoloured.setDevicePixelRatio(dpr)
            return QIcon(recoloured)
        scaled.setDevicePixelRatio(dpr)
        icon = QIcon(scaled)
        if name != "folder":
            # B8-1405: A GREYED BUTTON KEEPS ITS TAB'S HUE. Left to itself Qt
            # draws a disabled icon as a grey copy of it, so a tab's folder
            # button read as the plain folder whenever it was greyed (Guided's
            # "Refinement profile" browse, greyed until its box is ticked,
            # beside the magenta Presets row: the beta 44 release check).
            # Light and Dark keep the hue and fade it, the way a greyed
            # control fades its text; Neutral (above) keeps Qt's grey, which
            # is that theme's one disabled look.
            icon.addPixmap(faded_pixmap(scaled, DISABLED_ICON_OPACITY),
                           QIcon.Mode.Disabled)
        return icon
    return QApplication.style().standardIcon(QStyle.StandardPixmap.SP_DirOpenIcon)


class WrappedText(QLabel):
    """A wrapped text that keeps the height it needs at the width it has.

    A column asks a wrapped label only for a guess (`minimumSizeHint`), and
    when room is short it gives it less than its lines need: on Check & Refine
    the last line of the yellow notice was cut in half. This one claims its
    height whenever its width, its text or its font changes. *notice*: the
    yellow box. The same way as `_WrapHint` of the scanner windows."""

    def __init__(self, text: str, parent=None, *, notice: bool = False):
        super().__init__(text, parent)
        self._laid_out = False       # a width nobody gave it means nothing
        if notice:
            self.setObjectName("warning")
        self.setWordWrap(True)

    def _claim(self) -> None:
        if not (self.isVisible() and self._laid_out):
            return
        had = self.minimumHeight()
        # with a minimum in place Qt never answers less than that
        self.setMinimumHeight(0)
        want = self.heightForWidth(self.width())
        self.setMinimumHeight(want if want > 0 else had)

    def resizeEvent(self, event) -> None:      # noqa: N802 (Qt override)
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width() \
                or not self._laid_out:
            self._laid_out = self.isVisible()
            self._claim()

    def showEvent(self, event) -> None:      # noqa: N802 (Qt override)
        super().showEvent(event)
        self._claim()

    def changeEvent(self, event) -> None:      # noqa: N802 (Qt override)
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self._claim()

    def setText(self, text: str) -> None:      # noqa: N802 (Qt override)
        super().setText(text)
        self._claim()


def set_folder_icon_beside_text(btn: QPushButton, name: str) -> None:
    """The folder icon *name* on a button that also has a label. The folder is
    drawn below the middle of its own picture, and Qt leaves 4 px before the
    text: here its middle is that of the capitals, with 8 px before them."""
    side, gap, up = 14, 4, 1.25
    icon, both = load_folder_icon(name), QIcon()
    dpr = QApplication.primaryScreen().devicePixelRatio()
    for mode in (QIcon.Mode.Normal, QIcon.Mode.Disabled):
        px = QPixmap(round((side + gap) * dpr), round(side * dpr))
        px.setDevicePixelRatio(dpr)
        px.fill(Qt.GlobalColor.transparent)
        p = QPainter(px)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        glyph = icon.pixmap(QSize(side, side), dpr, mode)
        p.drawPixmap(QRectF(0, -up, side, side), glyph, QRectF(glyph.rect()))
        p.end()
        both.addPixmap(px, mode)
    btn.setIcon(both)
    btn.setIconSize(QSize(side + gap, side))
    btn.setProperty("themed_folder_beside_text", name)


def _has_light_ground() -> bool:
    """True when the appearance on screen paints a PALE ground.

    Both callers use this to choose between two shipped assets — the folder
    glyph recoloured for a pale ground, and the ``*_dark`` sibling of a preset
    icon. The question they are really asking is about the GROUND, not about
    Light: it was written as ``is_light()``, which answered *no* for Neutral
    and put light line art on a light-grey panel — an invisible folder button,
    the icon form of the theme's most-repeated trap. ``has_dark_ground`` is the
    one place that knows, and a fourth appearance is a row in its table.
    """
    from ui.theme import active_mode, has_dark_ground
    return not has_dark_ground(active_mode())


def _dark_glyph_ink() -> str:
    """The ink a glyph is recoloured to on a pale ground, per appearance."""
    from ui.theme import APPEARANCE_NEUTRAL, active_mode
    from ui import neutral_styles
    if active_mode() == APPEARANCE_NEUTRAL:
        return neutral_styles.NM_TEXT_MAIN
    return "#22211f"        # the light theme's wordmark ink, unchanged


def load_preset_icon(name: str) -> QIcon:
    """Load a preset +/- icon, switching to the *_dark variant in light mode.

    `name` is the bare asset stem ("plus" or "minus"). On a light palette,
    we load the *_dark.svg sibling so the glyph reads on the warm-white
    Presets row.
    """
    from core.resource_path import resource_path
    stem = f"{name}_dark" if _has_light_ground() else name
    return QIcon(str(resource_path(f"assets/{stem}.svg")))


def load_tinted_folder_icon(color: str, size: int = 22) -> QIcon:
    """The standard folder glyph tinted in an arbitrary accent ``color``.

    Repaints every opaque pixel of ``folder.png`` via SourceIn, preserving the
    icon's alpha mask (same trick :func:`load_folder_icon` uses for the
    light-theme recolour). Spectrum accents read on both COLOURED themes, so no
    light/dark variant is needed. Used where a browse button should match its
    dialog's masthead accent rather than a tab-coded variant.

    Under Neutral there is one accent, so every tinted glyph in the app —
    browse buttons, reveal buttons, the preset star's folder twin — comes out
    of here in ACTION. Light and Dark get exactly the colour they asked for."""
    from core.resource_path import resource_path
    from ui.theme import accent_for
    color = accent_for(color)
    from PyQt6.QtGui import QGuiApplication, QImage, QPainter

    dpr = QGuiApplication.primaryScreen().devicePixelRatio()
    phys = round(size * dpr)
    src_px = QPixmap(str(resource_path("assets/folder/folder.png")))
    if src_px.isNull():
        return QApplication.style().standardIcon(QStyle.StandardPixmap.SP_DirIcon)
    scaled = src_px.scaled(phys, phys,
                           Qt.AspectRatioMode.KeepAspectRatio,
                           Qt.TransformationMode.SmoothTransformation)
    img = scaled.toImage().convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    painter = QPainter(img)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(img.rect(), QColor(color))
    painter.end()
    out = QPixmap.fromImage(img)
    out.setDevicePixelRatio(dpr)
    return QIcon(out)


def load_reveal_folder_icon(color: str, size: int = 22) -> QIcon:
    """A distinct “reveal in the file manager” glyph — a folder with a small
    arrow springing out of it — painted in an accent ``color`` (Knut). Kept
    visually different from the plain folder glyph used to *load* a file, so
    the two buttons don't read as the same action. One accent under Neutral,
    see :func:`load_tinted_folder_icon`."""
    from PyQt6.QtGui import QGuiApplication, QImage, QPainter, QPainterPath, QPen
    from ui.theme import accent_for
    color = accent_for(color)

    dpr = QGuiApplication.primaryScreen().devicePixelRatio()
    phys = round(size * dpr)
    img = QImage(phys, phys, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    c = QColor(color)
    s = phys
    pen = QPen(c)
    pen.setWidthF(max(1.4, s * 0.075))
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    # Folder body (lower-left), leaving room for the arrow top-right.
    fx, fy, fw, fh = s * 0.12, s * 0.40, s * 0.60, s * 0.42
    tab = QPainterPath()
    tab.moveTo(fx, fy)
    tab.lineTo(fx + fw * 0.34, fy)
    tab.lineTo(fx + fw * 0.46, fy - s * 0.09)
    tab.lineTo(fx + fw, fy - s * 0.09)
    p.drawPath(tab)
    p.drawRoundedRect(int(fx), int(fy - s * 0.09), int(fw), int(fh + s * 0.09),
                      int(s * 0.05), int(s * 0.05))
    # Arrow springing out to the upper-right.
    a0x, a0y = s * 0.52, s * 0.42
    a1x, a1y = s * 0.86, s * 0.14
    p.drawLine(int(a0x), int(a0y), int(a1x), int(a1y))
    head = QPainterPath()
    head.moveTo(a1x - s * 0.16, a1y + s * 0.02)
    head.lineTo(a1x, a1y)
    head.lineTo(a1x - s * 0.02, a1y + s * 0.16)
    p.drawPath(head)
    p.end()
    out = QPixmap.fromImage(img)
    out.setDevicePixelRatio(dpr)
    return QIcon(out)


def set_reveal_folder_icon(btn: QPushButton, color: str) -> None:
    """Stamp the reveal-folder glyph (tab accent) and tag for theme refresh."""
    from PyQt6.QtCore import QSize
    btn.setIcon(load_reveal_folder_icon(color))
    btn.setIconSize(QSize(20, 20))
    btn.setProperty("themed_reveal_icon", color)


def load_magenta_folder_icon() -> QIcon:
    """The standard folder glyph tinted in the app's spectrum magenta — used by
    the "open an existing profile" button beside the built-in-presets star, so
    the two read as a matched pair (#70)."""
    from ui.styles import SPEC_MAGENTA
    return load_tinted_folder_icon(SPEC_MAGENTA, size=22)


def defer_clear_button_focus(_root=None) -> None:
    """Drop the initial focus off any button Qt auto-focused when a tab/dialog is
    shown, so the space bar can't activate it before the user clicks or tabs to
    it. Input fields keep their focus; a dialog's default button still answers
    Enter, since that doesn't need focus — only the stray space-activation goes
    away. (Knut: space was toggling modes / opening file pickers / popping
    tooltips on fresh tab or dialog entry.)

    Run across a few passes: a dialog's *default* button re-grabs focus during
    window activation, so a single deferred clear can fire too early to stick.
    Each pass only clears a button, never an input the user has since focused."""
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QAbstractButton, QApplication

    # ASK THE WINDOW TOO, NOT ONLY THE APPLICATION. `QApplication.focusWidget()`
    # is None while the window is not active, so a pass that ran in such a
    # moment cleared nothing, and the button got the focus back the instant
    # the window was activated: a dialog shown while ChromIQ is in the
    # background, and the suite's intermittent red on a loaded machine
    # (test_space_bar_focus, three times in beta 42). The window keeps its own
    # focus widget while inactive, and that is the one activation restores.
    from PyQt6 import sip as _sip
    def _clear() -> None:
        cands = [QApplication.focusWidget()]
        if _root is not None:
            try:
                if not _sip.isdeleted(_root):
                    cands.append(_root.window().focusWidget())
            except (RuntimeError, AttributeError):
                pass
        for fw in cands:
            if isinstance(fw, QAbstractButton):
                fw.clearFocus()
    for _delay in (0, 40, 150):
        QTimer.singleShot(_delay, _clear)


class GlyphAccentButton:
    """A flat icon-only button whose glyph is PAINTED, in an accent colour.

    Six buttons in this module draw their own mark rather than loading an
    image: the patch grid, the stacked pages, the strip read, the measured
    chart, the reveal-folder tray and the image file. They are handed a
    spectrum accent at construction — the tab's own hue — and every one of them
    used to paint it raw:

        color = QColor(self._color)          # whatever the tab handed us
        def set_appearance(self, mode): pass # "theme-independent"

    That comment was true while the app had two appearances that both wanted
    the hue. **Neutral has one accent**, so a mark that keeps its own is the
    theme's rule broken six times over — and the six are exactly the marks the
    owner was looking at when he said *"in general some icons still have
    colors"*: the grid, the list and the upload glyphs on the Create Chart row.

    So the colour is no longer resolved at construction. It is resolved at
    PAINT time, through :func:`ui.theme.accent_for`, which returns its argument
    unchanged in Light and Dark — the two shipped appearances do not move a
    pixel — and the single ACTION value in Neutral. This is the shape
    :meth:`ui.tooltip_button.TooltipButton._set_icon` already uses for the ~600
    ⓘ rings, and it is here for the same reason: a colour resolved once at
    construction keeps the appearance it was born in, and Preferences can
    switch appearance without a restart.

    ``set_appearance`` therefore records the mode it was handed and asks for a
    repaint. Recording it matters: a dialog that resolved its own setting can
    be showing an appearance the application palette does not, and a mark
    inside it must follow the window it is in, not the app.
    """

    #: The appearance this button was last told about; ``None`` means "ask the
    #: live application palette", which is right until somebody says otherwise.
    _mode: "str | None" = None

    def set_appearance(self, mode: str) -> None:
        """Keep the appearance and repaint the mark in it."""
        from ui.theme import CONCRETE_APPEARANCES
        # An appearance this component does not recognise is not folded into
        # one it does: it becomes None, which means "ask the live application
        # palette" and is the answer that was right before anybody spoke.
        self._mode = mode if mode in CONCRETE_APPEARANCES else None
        self.update()

    def _glyph_colour(self) -> QColor:
        """The colour to draw this mark in, for the appearance it is in."""
        from ui.theme import accent_for
        return QColor(accent_for(self._color, self._mode))


class PatchGridButton(GlyphAccentButton, QToolButton):
    """A small grid-of-patches glyph button, painted in a given accent colour.

    Mirrors ``BuiltinPresetButton``'s painted-glyph approach (crisp on Retina,
    no PNG asset) and its 40×40 / ``#tooltip_btn`` styling, so it sits as a
    matched sibling beside the folder and star buttons. The 3×3 grid reads as a
    chart patch set / layout — used for the "load a chart layout" buttons on the
    Create Chart (magenta) and Print Chart (amber) tabs (#70, Knut)."""

    GRID_FRAC = 0.60   # glyph box as a fraction of the button
    GRID_N    = 3      # squares per side

    def __init__(self, color: str, parent: QWidget | None = None, *,
                 page: bool = False) -> None:
        super().__init__(parent)
        self._color = color
        # page=True draws a folded-corner document around a smaller grid — "load a
        # chart PAGE" (Knut's option C, used on the Print + Measure tabs).
        self._page = page
        self.setObjectName("tooltip_btn")
        self.setFixedSize(QSize(40, 40))
        # Icon-only, mouse-operated: never take keyboard focus, so the space bar
        # can't activate it just because a tab handed it the initial focus (Knut).
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hover = False

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, ev) -> None:  # noqa: N802
        super().paintEvent(ev)  # QSS background (incl. :hover) under the glyph
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        s = float(min(self.width(), self.height()))
        color = self._glyph_colour()
        if not self.isEnabled():
            color.setAlpha(70)      # parked (e.g. FROM PROFILE GAMUT active)
        elif not self._hover:
            color.setAlpha(230)
        cx, cy = self.width() / 2.0, self.height() / 2.0
        if self._page:
            # A document with a folded top-right corner, around a smaller grid
            # (Knut's option C).
            pw, ph = s * 0.54, s * 0.68
            ear = s * 0.15
            x0, y0 = cx - pw / 2.0, cy - ph / 2.0
            x1, y1 = x0 + pw, y0 + ph
            pen = QPen(color, max(1.2, s * 0.05))
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            page = QPainterPath()
            page.moveTo(x0, y0)
            page.lineTo(x1 - ear, y0)
            page.lineTo(x1, y0 + ear)
            page.lineTo(x1, y1)
            page.lineTo(x0, y1)
            page.closeSubpath()
            p.drawPath(page)
            fold = QPainterPath()          # the little folded-corner triangle
            fold.moveTo(x1 - ear, y0)
            fold.lineTo(x1 - ear, y0 + ear)
            fold.lineTo(x1, y0 + ear)
            p.drawPath(fold)
            self._draw_grid(p, cx, cy + s * 0.02, s * 0.34, color)
        else:
            self._draw_grid(p, cx, cy, s * self.GRID_FRAC, color)
        p.end()

    def _draw_grid(self, p: "QPainter", cx: float, cy: float, side: float,
                   color: "QColor") -> None:
        gap = side * 0.16
        cell = (side - (self.GRID_N - 1) * gap) / self.GRID_N
        x0, y0 = cx - side / 2.0, cy - side / 2.0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        rad = cell * 0.22
        for r in range(self.GRID_N):
            for c in range(self.GRID_N):
                p.drawRoundedRect(
                    QRectF(x0 + c * (cell + gap), y0 + r * (cell + gap), cell, cell),
                    rad, rad)


class StackedPagesButton(GlyphAccentButton, QToolButton):
    """Two stacked document pages, the front one carrying a small patch grid,
    painted in a given accent colour — "reopen a profiling project you started
    earlier". The front page **fully occludes** the one behind it (rendered on a
    transparent layer with a clear-composition knockout, so there is no
    see-through — Sebastian). Same flat 40×40 / ``#tooltip_btn`` styling as the
    other icon-only load buttons."""

    FRAC = 0.72
    GRID_N = 2

    def __init__(self, color: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._color = color
        self.setObjectName("tooltip_btn")
        self.setFixedSize(QSize(40, 40))
        # Icon-only, mouse-operated: never take keyboard focus, so the space bar
        # can't activate it just because a tab handed it the initial focus (Knut).
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hover = False

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(event)

    @staticmethod
    def _page_path(x: float, y: float, w: float, h: float, fold: float
                   ) -> QPainterPath:
        pp = QPainterPath()
        pp.moveTo(x, y)
        pp.lineTo(x + w - fold, y)
        pp.lineTo(x + w, y + fold)
        pp.lineTo(x + w, y + h)
        pp.lineTo(x, y + h)
        pp.closeSubpath()
        return pp

    def _draw_page(self, gp: QPainter, x: float, y: float, w: float, h: float,
                   fold: float, color: QColor, sw: float, grid_n: int = 0) -> None:
        _p = QPen(color)
        _p.setWidthF(sw)
        _p.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        _p.setCapStyle(Qt.PenCapStyle.RoundCap)
        gp.setPen(_p)
        gp.setBrush(Qt.BrushStyle.NoBrush)
        gp.drawPath(self._page_path(x, y, w, h, fold))
        # Folded corner.
        corner = QPainterPath()
        corner.moveTo(x + w - fold, y)
        corner.lineTo(x + w - fold, y + fold)
        corner.lineTo(x + w, y + fold)
        gp.drawPath(corner)
        if grid_n:
            gs = w * 0.22
            gg = w * 0.13
            gw = grid_n * gs + (grid_n - 1) * gg
            gx = x + (w - gw) / 2
            gy = y + h * 0.36
            gp.setPen(Qt.PenStyle.NoPen)
            gp.setBrush(color)
            for r in range(grid_n):
                for c in range(grid_n):
                    gp.drawRoundedRect(
                        QRectF(gx + c * (gs + gg), gy + r * (gs + gg), gs, gs),
                        gs * 0.24, gs * 0.24)

    def paintEvent(self, ev) -> None:  # noqa: N802
        super().paintEvent(ev)  # QSS background (incl. :hover) under the glyph
        dpr = self.devicePixelRatioF()
        layer = QPixmap(int(self.width() * dpr), int(self.height() * dpr))
        layer.setDevicePixelRatio(dpr)
        layer.fill(Qt.GlobalColor.transparent)
        gp = QPainter(layer)
        gp.setRenderHint(QPainter.RenderHint.Antialiasing)

        box = min(self.width(), self.height()) * self.FRAC
        cx = self.width() / 2.0
        cy = self.height() / 2.0
        color = self._glyph_colour()
        if not self._hover:
            color.setAlpha(230)
        sw = 1.7
        pw = box * 0.52
        ph = box * 0.64
        fold = pw * 0.26
        dx = box * 0.11
        dy = box * 0.10
        # Back page (up-right).
        self._draw_page(gp, cx - pw / 2 + dx, cy - ph / 2 - dy, pw, ph, fold,
                        color, sw)
        # Knock out the front-page silhouette (+ a gap ring) so the back page
        # can't show through, then draw the front page with its grid.
        fx = cx - pw / 2 - dx
        fy = cy - ph / 2 + dy
        front = self._page_path(fx, fy, pw, ph, fold)
        gp.save()
        gp.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
        clear_pen = QPen(QColor(0, 0, 0, 255))
        clear_pen.setWidthF(2.6)
        gp.setPen(clear_pen)
        gp.setBrush(QColor(0, 0, 0, 255))
        gp.drawPath(front)
        gp.restore()
        self._draw_page(gp, fx, fy, pw, ph, fold, color, sw, grid_n=self.GRID_N)
        gp.end()

        p = QPainter(self)
        p.drawPixmap(0, 0, layer)
        p.end()


class StripReadButton(GlyphAccentButton, QToolButton):
    """A single strip (column) of patches with a scan arrow above it, painted in
    a given accent colour — "read a strip". The Measure-tab sibling of
    :class:`PatchGridButton`: same flat 40×40 / ``#tooltip_btn`` styling (just
    the glyph at rest, a faint highlight on hover), so the load buttons across
    tabs read as one family. Used for "load a chart (.ti2) to measure"
    (Sebastian)."""

    FRAC = 0.64
    N_PATCHES = 4

    def __init__(self, color: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._color = color
        self.setObjectName("tooltip_btn")
        self.setFixedSize(QSize(40, 40))
        # Icon-only, mouse-operated: never take keyboard focus, so the space bar
        # can't activate it just because a tab handed it the initial focus (Knut).
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hover = False

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, ev) -> None:  # noqa: N802
        super().paintEvent(ev)  # QSS background (incl. :hover) under the glyph
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = min(self.width(), self.height()) * self.FRAC
        cx = self.width() / 2.0
        y0 = (self.height() - side) / 2.0
        color = self._glyph_colour()
        if not self._hover:
            color.setAlpha(230)
        # Column of patches (lower ~70%).
        cw = side * 0.30
        ch = side * 0.14
        gap = side * 0.045
        top = y0 + side * 0.30
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        rad = cw * 0.22
        for i in range(self.N_PATCHES):
            p.drawRoundedRect(QRectF(cx - cw / 2, top + i * (ch + gap), cw, ch),
                              rad, rad)
        # Scan arrow above, pointing down into the strip.
        pen = QPen(color)
        pen.setWidthF(1.9)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        a_top = y0 + side * 0.02
        a_bot = top - side * 0.05
        p.drawLine(QPointF(cx, a_top), QPointF(cx, a_bot))
        head = side * 0.11
        p.drawLine(QPointF(cx, a_bot), QPointF(cx - head, a_bot - head))
        p.drawLine(QPointF(cx, a_bot), QPointF(cx + head, a_bot - head))
        p.end()


class MeasuredChartButton(GlyphAccentButton, QToolButton):
    """A grid-of-patches glyph with a checkmark, painted in a given accent
    colour — the "measured chart" sibling of :class:`PatchGridButton`.

    The plain grid means "a chart"; the tick means "…that has been measured",
    so it reads as a measurement file (.ti3 / i1Profiler .txt). Used for the
    "load measurement data" buttons on the Build Profile tab (cyan), matching
    the icon-only load buttons on Create Chart / Print / Measure (Sebastian).
    Same flat 40×40 / ``#tooltip_btn`` styling as its siblings: nothing but the
    glyph at rest, a faint highlight on hover."""

    GRID_FRAC = 0.56   # a touch smaller than PatchGridButton to leave room
    GRID_N    = 3

    def __init__(self, color: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._color = color
        self.setObjectName("tooltip_btn")
        self.setFixedSize(QSize(40, 40))
        # Icon-only, mouse-operated: never take keyboard focus, so the space bar
        # can't activate it just because a tab handed it the initial focus (Knut).
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hover = False

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, ev) -> None:  # noqa: N802
        super().paintEvent(ev)  # QSS background (incl. :hover) under the glyph
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = min(self.width(), self.height()) * self.GRID_FRAC
        gap  = side * 0.16
        cell = (side - (self.GRID_N - 1) * gap) / self.GRID_N
        # Nudge the grid up-left so the tick sits in the freed bottom-right.
        x0 = (self.width() - side) / 2.0 - self.width() * 0.05
        y0 = (self.height() - side) / 2.0 - self.height() * 0.05
        color = self._glyph_colour()
        if not self._hover:
            color.setAlpha(230)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        rad = cell * 0.22
        for r in range(self.GRID_N):
            for c in range(self.GRID_N):
                x = x0 + c * (cell + gap)
                y = y0 + r * (cell + gap)
                p.drawRoundedRect(QRectF(x, y, cell, cell), rad, rad)
        # Checkmark, bottom-right, over the grid.
        w = self.width()
        h = self.height()
        pen = QPen(color)
        pen.setWidthF(2.2)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        tick = QPainterPath()
        tick.moveTo(w * 0.55, h * 0.64)
        tick.lineTo(w * 0.66, h * 0.77)
        tick.lineTo(w * 0.86, h * 0.48)
        p.drawPath(tick)
        p.end()


def set_folder_icon(btn: QPushButton, name: str) -> None:
    """Set a folder-glyph icon on `btn` and tag it for live theme refresh."""
    btn.setIcon(load_folder_icon(name))
    btn.setProperty("themed_folder_icon", name)


def set_preset_icon(btn: QPushButton, name: str) -> None:
    """Set a preset +/- icon on `btn` and tag it for live theme refresh."""
    btn.setIcon(load_preset_icon(name))
    btn.setProperty("themed_preset_icon", name)


def folder_icon_ink(name: str) -> "QColor | None":
    """The colour :func:`load_folder_icon` paints *name* in, read off the icon
    it returns (the average of its opaque pixels), so a glyph beside a folder
    button can take exactly that colour in every appearance: the PNG's own hue
    in Light and Dark, ACTION in Neutral, the dark ink on a pale ground."""
    icon = load_folder_icon(name)
    img = icon.pixmap(20, 20).toImage()
    if img.isNull():
        return None
    r = g = b = n = 0
    for y in range(img.height()):
        for x in range(img.width()):
            c = img.pixelColor(x, y)
            if c.alpha() >= 200:
                r += c.red()
                g += c.green()
                b += c.blue()
                n += 1
    if not n:
        return None
    return QColor(round(r / n), round(g / n), round(b / n))


def load_folder_twin_icon(glyph: str, folder: str) -> QIcon:
    """The ``assets/<glyph>.svg`` line art painted in the colour of the folder
    icon *folder* (:func:`folder_icon_ink`). Falls back to the preset loader's
    grey when the folder has no readable colour."""
    from core.resource_path import resource_path
    from PyQt6.QtGui import QGuiApplication, QImage, QPainter
    from PyQt6.QtSvg import QSvgRenderer
    ink = folder_icon_ink(folder)
    if ink is None:
        return load_preset_icon(glyph)
    dpr = QGuiApplication.primaryScreen().devicePixelRatio()
    phys = round(20 * dpr)
    img = QImage(phys, phys, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    painter = QPainter(img)
    QSvgRenderer(str(resource_path(f"assets/{glyph}.svg"))).render(painter)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(img.rect(), ink)
    painter.end()
    out = QPixmap.fromImage(img)
    out.setDevicePixelRatio(dpr)
    return QIcon(out)


def set_folder_twin_icon(btn: QPushButton, glyph: str, folder: str) -> None:
    """Set a glyph in the folder button *folder*'s colour on `btn`, and tag
    it for live theme refresh (challenge 3 of beta 42, B8-1036: the presets
    gear was painted in the +/- grey beside a pink folder button)."""
    btn.setIcon(load_folder_twin_icon(glyph, folder))
    btn.setProperty("themed_folder_twin_icon", f"{glyph}|{folder}")


def apply_themed_icons(root: QWidget) -> None:
    """Reload every theme-aware icon under `root`.

    Walks all QPushButtons and re-runs the appropriate loader for buttons
    tagged by set_folder_icon / set_preset_icon / make_browse_button. Call
    from MainWindow.apply_theme so palette-dependent icons repaint without
    requiring an app restart.
    """
    for btn in root.findChildren(QPushButton):
        folder_name = btn.property("themed_folder_icon")
        if folder_name:
            btn.setIcon(load_folder_icon(str(folder_name)))
            continue
        beside = btn.property("themed_folder_beside_text")
        if beside:
            set_folder_icon_beside_text(btn, str(beside))
            continue
        preset_name = btn.property("themed_preset_icon")
        if preset_name:
            btn.setIcon(load_preset_icon(str(preset_name)))
            continue
        twin = btn.property("themed_folder_twin_icon")
        if twin and "|" in str(twin):
            glyph, folder = str(twin).split("|", 1)
            btn.setIcon(load_folder_twin_icon(glyph, folder))
            continue
        tinted = btn.property("themed_tinted_folder")
        if tinted:
            btn.setIcon(load_tinted_folder_icon(str(tinted), size=20))
            continue
        reveal_color = btn.property("themed_reveal_icon")
        if reveal_color:
            btn.setIcon(load_reveal_folder_icon(str(reveal_color)))
    # The five-cell rule under each tab's headline card, and the coloured mark
    # its headline ends in. Both resolve an accent, and both are built in the
    # tab files rather than here, so this walker is where a live appearance
    # switch reaches them -- there is no per-tab set_appearance to rely on.
    from PyQt6.QtWidgets import QFrame, QLabel
    from ui.theme import accent_for
    for seg in root.findChildren(QFrame):
        hue = seg.property(SPECTRUM_HUE)
        if hue:
            seg.setStyleSheet(
                f"background-color: {accent_for(str(hue))}; border: none;")
    for lbl in root.findChildren(QLabel):
        if lbl.property(_ACCENT_HTML_TPL):
            reapply_accent_html(lbl)


#: Property key: the spectrum hue a five-cell card rule was built from.
SPECTRUM_HUE = "spectrum_hue"
#: Property keys: the rich-text template a headline was built from, and the
#: accent values its placeholders were filled with.
_ACCENT_HTML_TPL  = "_chromiq_accent_html_tpl"
_ACCENT_HTML_ARGS = "_chromiq_accent_html_args"


def spectrum_cell(parent: "QWidget", colour: str) -> "QWidget":
    """One 22x2 cell of the five-cell rule under a tab's headline card.

    "Feed the beast!", "Keep calm!", "Ready to build?", "Are you nervous?" and
    the patch count all sit above the same five-cell rule, built five times in
    five files from ``TAB_COLORS``. It is DECORATION -- the same five cells on
    every tab, saying nothing about which tab you are on -- so in Neutral it
    takes the theme's single accent and stops being five hues, exactly as the
    Create Chart card already does.

    The hue is kept on the widget rather than in a local, so
    :func:`apply_themed_icons` can repaint the cell when the appearance changes
    under it. Preferences switches appearance without a restart, and a colour
    resolved once at construction keeps the appearance it was born in.

    Light and Dark get ``colour`` itself: :func:`ui.theme.accent_for` returns
    its argument unchanged there.
    """
    from PyQt6.QtWidgets import QFrame
    from ui.theme import accent_for
    seg = QFrame(parent)
    seg.setFixedSize(22, 2)
    seg.setProperty(SPECTRUM_HUE, colour)
    seg.setStyleSheet(f"background-color: {accent_for(colour)}; border: none;")
    return seg


def set_accent_html(label: "QWidget", template: str, **accents: str) -> None:
    """Rich-text whose accent colours follow the appearance on screen.

    Four tab headlines end in a coloured mark -- ``Feed the beast!`` in amber,
    ``Keep calm!`` in green -- written as an inline ``<span style="color: ...">``
    inside the translated string. An inline colour beats the stylesheet, so
    those marks kept their hue in a theme that has none, and they are what the
    owner was looking at along with the icons.

    ``template`` is the TRANSLATED string, placeholders still in it;
    ``accents`` are the values to fill them with. Both are kept on the label so
    a live appearance switch can re-run the substitution -- the translation is
    not re-fetched, so this cannot go stale against the catalogue.
    """
    label.setProperty(_ACCENT_HTML_TPL, template)
    label.setProperty(_ACCENT_HTML_ARGS, dict(accents))
    reapply_accent_html(label)


def reapply_accent_html(label: "QWidget") -> None:
    """Re-fill a :func:`set_accent_html` label for the current appearance."""
    tpl = label.property(_ACCENT_HTML_TPL)
    if not tpl:
        return
    from ui.theme import accent_for
    args = label.property(_ACCENT_HTML_ARGS) or {}
    label.setText(str(tpl).format(
        **{k: accent_for(v) for k, v in dict(args).items()}))


#: What :func:`tint_dialog_primary` appends to a button's own sheet, so that a
#: second tint takes the place of the first.
_TINT_START, _TINT_END = "/*tint*/", "/*tinted*/"


def tint_dialog_primary(dlg: "QWidget", color: str) -> None:
    """Stamp tab accent color onto every QPushButton#primary inside a dialog (v2 only).

    Safe to call on any dialog — no-op if no primary buttons are present.

    **One accent under Neutral, and the label goes with the appearance.** This
    is the single busiest accent site in the app — sixty-odd call sites across
    every tab. The label comes from :func:`primary_label`, the one rule for
    every filled button: white in Light, near-black in Dark, ON_ACTION in
    Neutral.

    The colour is kept on each button, so :func:`restyle_for_mode` writes it
    again when the look is switched while the window is open (4.3.138: "Start
    session" stayed green in Neutral and black in Light).
    """
    for btn in dlg.findChildren(QPushButton):
        if btn.objectName() == "primary":
            btn._cq_tint = color
            _tint_primary(btn)


def _tint_primary(btn: QPushButton, mode: "str | None" = None, *,
                  in_place: bool = False) -> None:
    """*in_place*: rules added to the button's sheet after the tint (a button
    that is not ready yet) stay after it."""
    from ui.theme import active_mode
    mode = mode or active_mode()
    rules = getattr(btn, "_cq_tint_qss", _tint_qss)(btn._cq_tint, mode)
    # APPEND, never replace. fit_button_width writes a min-width rule
    # into the button's own style sheet — the only thing the application
    # sheet's own min-width respects — and replacing the sheet here threw
    # it away, so the button collapsed to 72 px and clipped its label
    # again (Knut, #131 2026-07-28, the third report of this).
    existing, after = btn.styleSheet() or "", ""
    a, b = existing.find(_TINT_START), existing.find(_TINT_END)
    if 0 <= a < b:
        existing, after = existing[:a].rstrip("\n"), existing[b + len(_TINT_END):]
    if not in_place:
        existing, after = existing + after, ""
    btn.setStyleSheet(
        existing
        + f"\n{_TINT_START}{rules}{_TINT_END}"
        + after
    )
    # …and re-assert the width afterwards, so the order of the two never
    # matters again. Not in place: the width rule is still there, and writing
    # it again cuts off what was added after it.
    if not in_place:
        fit_button_width(btn)


def _tint_qss(colour: str, mode: str) -> str:
    """The rules :func:`tint_dialog_primary` gives a button."""
    from ui.theme import accent_for, by_mode
    color = accent_for(colour, mode)
    hover = primary_hover(color, mode)
    # Greyed as the main button of a tab is: no fill, the accent as its line
    # (4.3.143). It kept the whole fill, and looked ready to be pressed.
    # Neutral keeps the look it had.
    ground, label = by_mode(("#e8e6e1", "#a8a4a0"), ("#1e1e1e", "#484848"),
                            (color, primary_label(mode)), mode)
    return (
        f"QPushButton {{ background: {color}; border: 1px solid {color};"
        f" color: {primary_label(mode)}; font-weight: 700; }}"
        f"QPushButton:disabled {{ background: {ground}; color: {label}; }}"
        f"QPushButton:hover {{ background: {hover}; border-color: {hover}; }}")


#: The two labels a button filled in one of the five accents can have.
_ACCENT_LABEL_LIGHT, _ACCENT_LABEL_DARK = "#ffffff", "#0a0a0a"


def primary_label(mode: "str | None" = None) -> str:
    """The text colour on anything FILLED in the window's accent: a main
    button, the default button, the chosen side of a switch.

    THE ONE PLACE THIS IS DECIDED (Basti, 2026-12-31, for every window): white
    in Light, near-black in Dark, whatever the accent. Neutral has ON_ACTION on
    ACTION, 15.53:1, the one light-on-dark pairing that theme allows.

    Not for a fill that is no accent: the application's own black and white
    buttons have ``FALLBACK_LABEL``, the highlighted line of a drop-down list
    ``POPUP_HL_TEXT``. ``tests/test_text_on_an_accent_fill.py`` finds a label
    colour written down anywhere else.
    """
    from ui import neutral_styles
    from ui.theme import by_mode
    return by_mode(_ACCENT_LABEL_LIGHT, _ACCENT_LABEL_DARK,
                   neutral_styles.NM_ON_ACTION, mode)


def primary_hover(accent: str, mode: "str | None" = None,
                  factor: float = 0.82) -> str:
    """The hover fill for an accent-filled primary button.

    The coloured appearances darken the accent by ``factor``. ACTION has almost
    no room left below it — 0.82 x #101010 is #0d0d0d, a change nobody can see —
    so Neutral steps to TEXT_DIM instead, which is a visible move in the only
    direction this theme has (rule 1: never lighter than its ground).
    """
    from ui.theme import APPEARANCE_NEUTRAL, active_mode
    if (mode or active_mode()) == APPEARANCE_NEUTRAL:
        from ui import neutral_styles
        return neutral_styles.NM_TEXT_DIM
    r, g, b = int(accent[1:3], 16), int(accent[3:5], 16), int(accent[5:7], 16)
    return "#{:02x}{:02x}{:02x}".format(int(r * factor), int(g * factor),
                                        int(b * factor))


def disabled_primary_qss(accent: str, mode: "str | None" = None) -> str:
    """The ``QPushButton:disabled`` rule for an accent-filled primary button.

    Four tool dialogs wrote the same three literals for this — a pale fill and
    a pale label on light, a near-black fill and a mid-grey label on dark. A
    third appearance took the dark branch and put a near-black block on a
    light-grey window: the darkest thing in the dialog was the button you
    cannot press.

    Neutral's answer is the handoff's shape, not a value: **no fill, and the
    edge and label drop to DISABLED**. The edge was DASHED — the handoff's own
    shape — until the owner saw it on screen and ruled it out (2026-09-02:
    *"deactivated options have dotted lines in neutral mode - should be
    continuous"*). Do not put it back. Light and Dark get exactly the rule they
    have always had.
    """
    from ui.theme import APPEARANCE_NEUTRAL, active_mode, is_light
    mode = mode or active_mode()
    if mode == APPEARANCE_NEUTRAL:
        from ui import neutral_styles
        return (f"QPushButton:disabled {{ background: transparent;"
                f" border: 1px solid {neutral_styles.NM_DISABLED};"
                f" color: {neutral_styles.NM_DISABLED}; }}")
    light = mode == "light" if mode else is_light()
    dis_bg = "#e8e6e1" if light else "#1e1e1e"
    dis_fg = "#a8a4a0" if light else "#484848"
    return (f"QPushButton:disabled {{ background: {dis_bg};"
            f" border: 1px solid {accent}; color: {dis_fg}; }}")


def banner_qss(accent: str, wash: str, mode: "str | None" = None,
               kind: str = "warn", edge: "str | None" = None) -> str:
    """A one-line info / warning / error banner, as a full ``QLabel`` rule.

    ``accent`` is the hue the two coloured appearances use for the text and the
    edge; ``wash`` the ``rgba(...)`` fill behind it. Both are handed back
    unchanged there. ``edge`` gives the edge a colour of its own.

    Neutral has no hue to spend, so the banner is told apart by SHAPE — the
    handoff's escalation: a warning gains a 1px underline, a failure a 3px left
    bar. The text is dark ink on the raised surface either way; nothing here is
    allowed to be faint, because faint means disabled.
    """
    from ui.theme import APPEARANCE_NEUTRAL, active_mode
    if (mode or active_mode()) != APPEARANCE_NEUTRAL:
        return (f"QLabel {{ background: {wash}; color: {accent};"
                f" border: 1px solid {edge or accent}; border-radius: 4px;"
                f" padding: 8px 10px; }}")
    from ui import neutral_styles as _n
    # "note": a plain notice of several lines, one equal edge all round
    # (the Print Chart warning box's ruling); the underline stays for the
    # one-line warning banners it was kept for.
    mark = (f" border-left: 3px solid {_n.NM_ACTION};" if kind == "error"
            else "" if kind == "note"
            else f" border-bottom: 2px solid {_n.NM_ACTION};")
    return (f"QLabel {{ background: {_n.NM_BG_SURFACE}; color: {_n.NM_TEXT_MAIN};"
            f" border: 1px solid {_n.NM_BORDER};{mark}"
            f" border-radius: 4px; padding: 8px 10px; }}")


def info_box_qss(prefix: str, *, bg: str, border: str, title: str, body: str,
                 mode: "str | None" = None, kind: str = "note") -> str:
    """:func:`banner_qss`, for a titled box with a heading and a paragraph.

    THE SAME BOX, TWICE, AND BOTH WERE FOLDED. ``#airprintInfoBox`` (Print
    Chart) and ``#importInfoBox`` (the Measure tab's IMPORT module) are one
    shape: a rounded frame, a bold title, a body paragraph. Each picked its
    values with ``mode == "light"``, which has room for two answers — so the
    light-grey appearance took the DARK branch and got a near-black slab with a
    coloured title in the middle of a colourless window. Neither had ever been
    drawn by a census, because each needs a configuration to exist at all: the
    ``lp`` pipeline with a driverless printer, and a Verification run.

    Light and Dark are handed **exactly** the four values they asked for, so
    nothing moves there. Neutral answers the way :func:`banner_qss` already
    does: the raised surface, dark ink, and the escalation carried by SHAPE —
    a 2 px underline for a warning, a 3 px left bar for a failure, no mark for a
    plain note. ``kind`` is that escalation, and it is the only thing that says
    "this is a warning" once the amber is gone, so pass it honestly.

    ``prefix`` names the three object names together, which is how both existing
    boxes are already built: ``<prefix>InfoBox`` / ``<prefix>InfoTitle`` /
    ``<prefix>InfoBody``.
    """
    box, ttl, bdy = f"{prefix}InfoBox", f"{prefix}InfoTitle", f"{prefix}InfoBody"
    from ui.theme import APPEARANCE_NEUTRAL, active_mode
    if (mode or active_mode()) != APPEARANCE_NEUTRAL:
        return (f"#{box} {{ background-color: {bg}; border: 1px solid {border};"
                " border-radius: 6px; }"
                f"#{box} QLabel {{ background: transparent; }}"
                f"#{box} QLabel#{ttl} {{ font-weight: bold; color: {title}; }}"
                f"#{box} QLabel#{bdy} {{ color: {body}; }}")
    from ui import neutral_styles as _n
    mark = ""
    if kind == "error":
        mark = f" border-left: 3px solid {_n.NM_ACTION};"
    elif kind == "warn":
        mark = f" border-bottom: 2px solid {_n.NM_ACTION};"
    return (f"#{box} {{ background-color: {_n.NM_BG_SURFACE};"
            f" border: 1px solid {_n.NM_BORDER};{mark} border-radius: 6px; }}"
            f"#{box} QLabel {{ background: transparent; }}"
            f"#{box} QLabel#{ttl} {{ font-weight: bold;"
            f" color: {_n.NM_TEXT_MAIN}; }}"
            f"#{box} QLabel#{bdy} {{ color: {_n.NM_TEXT_DIM}; }}")


def load_refresh_icon(name: str) -> QIcon:
    """Load a colored refresh icon from assets/refresh/<name>.png.

    The five tab-coded variants are recoloured to ACTION under Neutral, the
    same way :func:`load_folder_icon` handles the folder set.

    Falls back to the OS browser-reload icon if the file is not found.
    """
    from core.resource_path import resource_path
    from PyQt6.QtGui import QGuiApplication
    from ui.theme import APPEARANCE_NEUTRAL, active_mode
    px = QPixmap(str(resource_path(f"assets/refresh/{name}.png")))
    if not px.isNull():
        dpr  = QGuiApplication.primaryScreen().devicePixelRatio()
        phys = round(20 * dpr)
        scaled = px.scaled(phys, phys,
                           Qt.AspectRatioMode.KeepAspectRatio,
                           Qt.TransformationMode.SmoothTransformation)
        if active_mode() == APPEARANCE_NEUTRAL:
            from PyQt6.QtGui import QImage, QPainter
            img = scaled.toImage().convertToFormat(
                QImage.Format.Format_ARGB32_Premultiplied)
            painter = QPainter(img)
            painter.setCompositionMode(
                QPainter.CompositionMode.CompositionMode_SourceIn)
            painter.fillRect(img.rect(), QColor(_dark_glyph_ink()))
            painter.end()
            scaled = QPixmap.fromImage(img)
        scaled.setDevicePixelRatio(dpr)
        return QIcon(scaled)
    return QApplication.style().standardIcon(QStyle.StandardPixmap.SP_BrowserReload)


#: Property keys used by :func:`set_ink` to remember what a label asked for.
_INK_SRC   = "_chromiq_ink_src"
_INK_LEVEL = "_chromiq_ink_level"
_INK_EXTRA = "_chromiq_ink_extra"


def _ink_value(src: str, mode: "str | None" = None) -> str:
    """The colour behind what a label asked for: the value itself, or the one
    a status ("status:hint", `ui.status_colours`) has in ``mode``."""
    from ui.status_colours import STATUS_PREFIX, status_text_colour
    if src.startswith(STATUS_PREFIX):
        return status_text_colour(src[len(STATUS_PREFIX):], mode)
    return src


def set_ink(widget, colour: str, extra: str = "", level: str = "main") -> None:
    """Colour ``widget``'s text, remembering the value it asked for.

    ``colour`` is the Light/Dark value — a status green, a warning amber, a
    magenta link, a ``#909090`` note. Light and Dark get it back unchanged; in
    Neutral it becomes dark ink at ``level`` (``"main"`` / ``"dim"`` /
    ``"faint"``), because in a colourless theme those meanings are carried by
    the WORDS. None of the three levels is faint enough to read as disabled —
    the tertiary value is 8.13:1 on the panel.

    ``extra`` is appended to the stylesheet verbatim, so a size or weight the
    label already had survives (``" font-size: 11px;"``).

    The value asked for is stored on the widget, so :func:`reapply_ink` can
    re-resolve it when the appearance changes under a window that is already
    open — a theme previewed from inside Preferences, or the apply_theme
    broadcast reaching a long-lived tab.
    """
    from ui.theme import ink_for
    widget.setProperty(_INK_SRC, colour)
    widget.setProperty(_INK_LEVEL, level)
    widget.setProperty(_INK_EXTRA, extra)
    widget.setStyleSheet(f"color: {ink_for(_ink_value(colour), level=level)};{extra}")


def reapply_ink(root, mode: str | None = None, *,
                status_only: bool = False) -> None:
    """Re-resolve every :func:`set_ink` colour under ``root`` for ``mode``.

    ``status_only``: just the labels of `ui.status_colours`, whose colour
    differs between Light and Dark."""
    from ui.status_colours import STATUS_PREFIX
    from ui.theme import ink_for
    for wgt in root.findChildren(QWidget):
        src = wgt.property(_INK_SRC)
        if not src or (status_only and not src.startswith(STATUS_PREFIX)):
            continue
        level = wgt.property(_INK_LEVEL) or "main"
        extra = wgt.property(_INK_EXTRA) or ""
        wgt.setStyleSheet(f"color: {ink_for(_ink_value(src, mode), mode, level=level)};{extra}")


def styled_for_mode(widget, make, mode: "str | None" = None) -> None:
    """Give *widget* the sheet ``make(mode)`` and keep *make*, so that
    :func:`restyle_for_mode` can write it again for another appearance while
    the window is open. *make* takes the mode, or None for the one on screen;
    it must not hold on to the window."""
    widget._cq_make_qss = make
    widget.setStyleSheet(make(mode))


def written_for_mode(label, make) -> None:
    """:func:`styled_for_mode` for a text that names a colour inside itself:
    give *label* the text ``make(mode)`` and keep *make* for the next look."""
    label._cq_make_text = make
    label.setText(make(None))


def note_qss(mode: "str | None" = None) -> str:
    """A maker for :func:`styled_for_mode`: a small note under a control."""
    from ui.theme import note_ink
    return f"color: {note_ink(mode)}; font-size: 11px;"


def text_ink_qss(before: str = "", after: str = ""):
    """A maker for :func:`styled_for_mode`: *before*, the colour of ordinary
    text in the palette on screen, then *after*. A question window that wrote
    that colour down once was left black on black when macOS switched to Dark
    under it (4.3.136)."""
    def make(_mode: "str | None" = None) -> str:
        from PyQt6.QtGui import QPalette
        from PyQt6.QtWidgets import QApplication
        ink = QApplication.palette().color(QPalette.ColorRole.WindowText).name()
        return f"{before}color: {ink};{after}"
    return make


def detail_inks(mode: str) -> "tuple[str, str]":
    """(main, dim) ink of the details in "Inspect a measurement / a profile"."""
    from ui import neutral_styles as _n
    from ui.styles import TEXT_DIM, TEXT_MAIN
    from ui.theme import by_mode
    return by_mode(("#1c1b18", "#5a5a5a"), (TEXT_MAIN, TEXT_DIM),
                   (_n.NM_TEXT_MAIN, _n.NM_TEXT_DIM), mode)


def detail_qss(which: str, tail: str = ""):
    """A maker for :func:`styled_for_mode`: a text of those details in the ink
    *which*, "main" or "dim", then *tail*."""
    def make(mode: "str | None" = None) -> str:
        from ui.theme import active_mode
        main, dim = detail_inks(mode or active_mode())
        return f"color: {main if which == 'main' else dim};{tail}"
    return make


def restyle_for_mode(root, mode: str) -> None:
    """Write every :func:`styled_for_mode` sheet of *root* and below again,
    every :func:`written_for_mode` text, and the fill of every
    :func:`tint_dialog_primary` button."""
    for wgt in (root, *root.findChildren(QWidget)):
        make = getattr(wgt, "_cq_make_qss", None)
        if make is not None:
            wgt.setStyleSheet(make(mode))
        make = getattr(wgt, "_cq_make_text", None)
        if make is not None:
            wgt.setText(make(mode))
        # not a button that has been given another sheet since (greyed out)
        if getattr(wgt, "_cq_tint", None) and _TINT_START in wgt.styleSheet():
            _tint_primary(wgt, mode, in_place=True)


def make_browse_button(
    parent: QWidget | None = None,
    tooltip: str = "Browse…",
    icon: str = "folder",
    color: str | None = None,
) -> QPushButton:
    """Create a standardised file-browse button with a folder icon.

    Pass the icon name (without path or extension) to select a colored variant,
    e.g. ``icon="folder_build"``. Pass ``color`` (a hex accent) to tint the
    plain folder glyph to an arbitrary colour instead — used where the button
    should match a dialog's masthead accent (e.g. the magenta Tools dialogs).
    The colour is kept on the button, so a look switched while the window is
    open paints it again (:func:`apply_themed_icons`).
    """
    btn = QPushButton(parent)
    btn.setObjectName("browse")
    btn.setFixedWidth(36)
    btn.setToolTip(tooltip)
    if color is not None:
        btn.setIcon(load_tinted_folder_icon(color, size=20))
        btn.setProperty("themed_tinted_folder", color)
    else:
        btn.setIcon(load_folder_icon(icon))
        btn.setProperty("themed_folder_icon", icon)
    btn.setIconSize(QSize(20, 20))
    return btn


def replace_log_line(
    log: QPlainTextEdit,
    prev_text: str | None,
    new_text: str | None,
) -> str | None:
    """Replace a single tracked status line in a QPlainTextEdit log, in place.

    Removes ``prev_text``'s block (if still present) along with exactly one
    adjacent block separator — the trailing one when anything follows, otherwise
    the leading one — so no blank line is left wherever the line sits. Then
    appends ``new_text`` when it is non-empty. Returns the text now being tracked
    (``new_text`` or ``None``), to store for the next call.

    Lets a tab show only the most recent of a recurring notice (e.g. the detected
    instrument) instead of stacking identical lines as files are reloaded.
    """
    # ASK BEFORE THE DOCUMENT SHRINKS — see `TailFollowLog.append_knowing`.
    following = log.is_at_bottom() if isinstance(log, TailFollowLog) else None
    if prev_text:
        found = log.document().find(prev_text)
        if not found.isNull():
            block = found.block()
            keep = QTextCursor.MoveMode.KeepAnchor
            cursor = QTextCursor(log.document())
            if block.next().isValid():
                cursor.setPosition(block.position())
                cursor.setPosition(block.next().position(), keep)
            elif block.previous().isValid():
                cursor.setPosition(block.position() - 1)
                cursor.setPosition(block.position() + len(block.text()), keep)
            else:
                cursor.setPosition(0)
                cursor.setPosition(len(block.text()), keep)
            cursor.removeSelectedText()
    if new_text:
        if following is not None:
            # The reader's line, as it stands after the removal, so that
            # putting them back does not have to guess how the removal moved
            # the view. Read after the removal and before the append.
            sb = log.verticalScrollBar()
            keep = sb.value()
            log.append_knowing(new_text, following)
            if not following:
                sb.setValue(min(keep, sb.maximum()))
            # AND NO `ensureCursorVisible` HERE, WHICH USED TO THROW A READER
            # AT THE BOTTOM TO THE TOP. That call scrolls to the widget's TEXT
            # CURSOR, and nothing in this function or in `appendPlainText`
            # moves it: on a pane filled by `setPlainText` and appends it sits
            # at position 0. Measured on a real `TailFollowLog`, 201 lines in a
            # 420x90 pane, parked at 196 of 196: after the replacement the
            # value was 0. `append_knowing` has already put the view where it
            # belongs, by the scroll bar rather than by the cursor.
        else:
            log.appendPlainText(new_text)
            log.ensureCursorVisible()
        return new_text
    return None


@dataclass

class RevealFolderButton(GlyphAccentButton, QToolButton):
    """A small painted "reveal in the file manager" glyph — an up-arrow rising
    out of an open-top tray — in a given accent colour. Same flat style as
    :class:`ImageFileButton` / :class:`PatchGridButton` so a row of icon
    buttons reads as one set (Sebastian)."""

    FRAC = 0.58

    def __init__(self, color: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._color = color
        self.setObjectName("tooltip_btn")
        self.setFixedSize(QSize(40, 40))
        # Icon-only, mouse-operated: never take keyboard focus, so the space bar
        # can't activate it just because a tab handed it the initial focus (Knut).
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hover = False

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, ev) -> None:  # noqa: N802
        super().paintEvent(ev)  # QSS background (incl. :hover) under the glyph
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = min(self.width(), self.height()) * self.FRAC
        cx = self.width() / 2.0
        y0 = (self.height() - side) / 2.0
        color = self._glyph_colour()
        if not self._hover:
            color.setAlpha(230)
        pen = QPen(color)
        pen.setWidthF(1.7)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        # Up-arrow (upper two-thirds).
        ax_top = y0 + side * 0.04
        ax_bot = y0 + side * 0.60
        p.drawLine(QPointF(cx, ax_bot), QPointF(cx, ax_top))
        head = side * 0.22
        p.drawLine(QPointF(cx, ax_top), QPointF(cx - head, ax_top + head))
        p.drawLine(QPointF(cx, ax_top), QPointF(cx + head, ax_top + head))
        # Open-top tray (lower third): ⊔ shape, a touch wider than the arrow
        # for a grounded "reveal" look (Sebastian).
        tw = side * 0.84
        ty = y0 + side * 0.66
        tb = y0 + side
        lip = side * 0.16
        tray = QPainterPath()
        tray.moveTo(cx - tw / 2, ty)
        tray.lineTo(cx - tw / 2, tb - lip)
        tray.quadTo(cx - tw / 2, tb, cx - tw / 2 + lip, tb)
        tray.lineTo(cx + tw / 2 - lip, tb)
        tray.quadTo(cx + tw / 2, tb, cx + tw / 2, tb - lip)
        tray.lineTo(cx + tw / 2, ty)
        p.drawPath(tray)
        p.end()


class ImageFileButton(GlyphAccentButton, QToolButton):
    """A small painted image-file glyph (frame + mountains + sun) in a given
    accent colour — sibling of :class:`PatchGridButton`, used for "load a
    TIFF image to print raw" on the Print Chart tab (#117, Knut)."""

    FRAC = 0.60

    def __init__(self, color: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._color = color
        self.setObjectName("tooltip_btn")
        self.setFixedSize(QSize(40, 40))
        # Icon-only, mouse-operated: never take keyboard focus, so the space bar
        # can't activate it just because a tab handed it the initial focus (Knut).
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hover = False

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, ev) -> None:  # noqa: N802
        super().paintEvent(ev)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = min(self.width(), self.height()) * self.FRAC
        x0 = (self.width() - side) / 2.0
        y0 = (self.height() - side) / 2.0
        color = self._glyph_colour()
        if not self._hover:
            color.setAlpha(230)
        pen = QPen(color)
        pen.setWidthF(1.6)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(x0, y0, side, side), 2.0, 2.0)
        # mountains
        path = QPainterPath()
        path.moveTo(x0 + side * 0.10, y0 + side * 0.82)
        path.lineTo(x0 + side * 0.38, y0 + side * 0.45)
        path.lineTo(x0 + side * 0.55, y0 + side * 0.65)
        path.lineTo(x0 + side * 0.72, y0 + side * 0.38)
        path.lineTo(x0 + side * 0.90, y0 + side * 0.82)
        p.drawPath(path)
        # sun
        p.setBrush(color)
        p.setPen(Qt.PenStyle.NoPen)
        r = side * 0.10
        p.drawEllipse(QRectF(x0 + side * 0.20, y0 + side * 0.16, 2 * r, 2 * r))
        p.end()

class GatedOption:
    """An option disabled when a tab's instrument/data gate is active.

    ``widgets`` are greyed out while the gate is active; ``neutralise`` clears the
    option in the collected params object right before the tool runs, so a flag
    enabled before the gate became active is never passed to colprof/profcheck.
    """
    widgets: list[QWidget] = field(default_factory=list)
    neutralise: Callable[[Any], None] = lambda params: None


#: The dynamic property every "ArgyllCMS commands" box carries (Create Chart's
#: Guided and Manual boxes, the Build Profile tab's four). The Preferences
#: switch "Show the ArgyllCMS commands ChromIQ runs" finds them all by this
#: mark (``MainWindow._apply_argyll_command_visibility``) rather than by a
#: list, so the next such box is covered the moment it carries the mark.
ARGYLL_COMMANDS_PROPERTY = "argyllCommands"


def ask_condition_question(parent, title: str, body: str, yes: str, no: str,
                           object_name: str = "condition_question") -> bool:
    """M-MERGE-CONDITION-ASK / M-AVERAGE-CONDITION-ASK (4.3.23 review round
    2, S-A3): one measurement records no measurement condition and another
    M1, M2 or M3. True for *yes* ("Merge them" / "Average them"). *no* is
    the default and the Escape button, so a closed window combines nothing,
    as the refusal before the question did."""
    box = QMessageBox(parent)
    box.setObjectName(object_name)
    box.setIcon(QMessageBox.Icon.NoIcon)
    box.setWindowTitle(title)
    box.setText(title)
    box.setInformativeText(body)
    dont = box.addButton(no, QMessageBox.ButtonRole.RejectRole)
    go = box.addButton(yes, QMessageBox.ButtonRole.AcceptRole)
    box.setDefaultButton(dont)
    box.setEscapeButton(dont)
    keep_message_box_inside_the_work_area(box, widen_when_it_fits=False)
    fit_message_box_buttons(box)
    box.exec()
    return box.clickedButton() is go
