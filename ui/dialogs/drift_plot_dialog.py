"""A themed 3D viewer for colverify's ``-W`` difference map.

colverify ``-W`` writes an X3DOM ``.x3d.html`` (plus sibling ``x3dom.css`` /
``x3dom.js``) that draws a line from each *target* colour to where the print
actually landed, with a dot at each end: green marks the reference, magenta the
measurement; white and black in Neutral. This dialog embeds that file in a
``QWebEngineView``, reusing the gamut viewer's HTML patch (page background +
full-height canvas) and its careful WebEngine teardown. The page's ground and
the dots' two colours follow the app's appearance; the lines keep theirs.
"""
from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QUrl, Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from core.logger import get_logger
from core.macos_quit import ALWAYS
from core.webengine_shutdown import drain_web_view
from ui.theme import APPEARANCE_NEUTRAL, active_mode, resolve_mode
from ui.status_colours import status_ink
from ui.styles import SPEC_GREEN, SPEC_MAGENTA
from ui.widgets import written_for_mode
from workflow.colverify_runner import colour_the_dots, x3d_colour
from workflow.gamut_viewer import _patch_html, repatch_background
from core.i18n import tr

log = get_logger(__name__)

# Page backgrounds matching the gamut viewer's frame (see GamutPanel).
_BG_DARK  = "#111111"
_BG_LIGHT = "#efebe6"


def webengine_available() -> bool:
    try:
        import PyQt6.QtWebEngineWidgets  # noqa: F401
        return True
    except ImportError:
        return False


#: The ground of the page on show: around the plot, and behind it.
_SET_GROUND = """(function() {
  var node = document.querySelector("scene background");
  if (!node || document.readyState != "complete") return false;
  document.documentElement.style.background = document.body.style.background = '%s';
  var sky = '%s';
  node.setAttribute("skyColor", sky);
  node.setAttribute("groundColor", sky);
  [["reference", '%s'], ["measurement", '%s']].forEach(function(dots) {
    document.querySelectorAll("material." + dots[0]).forEach(function(m) {
      m.setAttribute("diffuseColor", dots[1]);
    });
  });
  return true;
})()"""


def _legend_text(mode: "str | None" = None) -> str:
    """What the dots mean, in the words of the colours they have now."""
    if (mode or active_mode()) == APPEARANCE_NEUTRAL:
        # white words could not be read on the light grey: ordinary ink
        return tr(
            "Each line runs from the colour you asked for to the colour you got. "
            "<b>White</b> dots are the reference (target) values; <b>black</b> "
            "dots are your measurement. Drag to rotate, scroll to zoom.")
    # the two words in the colours of the dots, as text is written
    return tr(
        "Each line runs from the colour you asked for to the colour you got. "
        "<b><span style='color:{green};'>Green</span></b> dots are the reference "
        "(target) values; <b><span style='color:{magenta};'>magenta</span></b> "
        "dots are your measurement. Drag to rotate, scroll to zoom.").format(
            green=status_ink("ok", mode), magenta=status_ink("problem", mode))


class DriftPlotDialog(QDialog):
    """Modal 3D viewer for a colverify ``-W`` difference map."""
    QUIT_CLOSES_IT = ALWAYS          # `core.macos_quit`

    def __init__(self, html_path: Path, settings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("3D difference map"))
        self.setMinimumSize(640, 520)
        self.resize(760, 640)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)

        self._html_path = html_path
        self._mode = resolve_mode(settings.get("appearance", "auto"))
        # THE PAGE THE PLOT SITS ON. Folded into two answers, so the light-grey
        # appearance was handed `#111111` and opened a near-black window from a
        # light-grey one. Reached only after a colverify run has produced a
        # difference map, which is why nothing had rendered it. The dots get
        # colours of their own (:meth:`_dots`), which the legend names.
        bg = self._ground()
        # Patch the file in place: page background + full-height canvas. The
        # dots carry meaning: no accent remap (themed=False), but two colours
        # of the app's own.
        try:
            _patch_html(html_path, themed=False, bg=bg)
            colour_the_dots(html_path, *self._dots())
        except OSError:
            pass

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 12)
        layout.setSpacing(10)

        legend = QLabel(self)
        written_for_mode(legend, _legend_text)
        legend.setWordWrap(True)
        legend.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(legend)

        self._web_view = None
        try:
            from PyQt6.QtWebEngineWidgets import QWebEngineView
            view = QWebEngineView(self)
            view.page().setBackgroundColor(QColor(bg))
            try:
                from PyQt6.QtWebEngineCore import QWebEngineSettings
                view.settings().setAttribute(
                    QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True
                )
            except (ImportError, AttributeError):
                pass
            view.setUrl(QUrl.fromLocalFile(str(html_path)))
            self._web_view = view
            layout.addWidget(view, 1)
        except ImportError:
            fallback = QLabel(
                tr("Install PyQt6-WebEngine to view the interactive 3D difference map."),
                self,
            )
            fallback.setAlignment(Qt.AlignmentFlag.AlignCenter)
            fallback.setWordWrap(True)
            layout.addWidget(fallback, 1)

        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, self)
        bb.rejected.connect(self.reject)
        bb.accepted.connect(self.reject)
        layout.addWidget(bb)

    # ------------------------------------------------------------------
    def _ground(self) -> str:
        from ui.theme import by_mode
        from ui import neutral_styles as _n
        return by_mode(_BG_LIGHT, _BG_DARK, _n.NM_BG_VIEWER, self._mode)

    def _dots(self) -> "tuple[str, str]":
        """The reference's colour and the measurement's: the app's green and
        magenta. Neutral has no hues and tells them apart as light and dark."""
        from ui.theme import by_mode
        from ui import neutral_styles as _n
        hues = (SPEC_GREEN, SPEC_MAGENTA)
        return by_mode(hues, hues, (_n.NM_BG_INPUT, _n.NM_ACTION), self._mode)

    def set_appearance(self, mode: str) -> None:
        """The look was switched while the window is open. Reached by
        ``MainWindow.apply_theme``'s broadcast."""
        from ui.theme import accept_mode
        mode = accept_mode(mode)
        if mode == self._mode:
            return
        self._mode = mode
        if self._web_view is not None:
            ground = QColor(self._ground())
            repatch_background(self._html_path, self._ground())
            colour_the_dots(self._html_path, *self._dots())
            page = self._web_view.page()
            page.setBackgroundColor(ground)
            # The ground and the dots are changed on the page on show, which
            # stays turned as the user had turned it.
            page.runJavaScript(_SET_GROUND % (
                self._ground(), x3d_colour(self._ground()),
                *map(x3d_colour, self._dots())),
                self._load_unless)

    def _load_unless(self, changed) -> None:
        """The page was not there yet: load it, in the ground it has now."""
        if not changed and self._web_view is not None:
            self._web_view.setUrl(QUrl.fromLocalFile(str(self._html_path)))

    def _teardown_webengine(self) -> None:
        """Synchronously destroy the web view when the dialog closes, so it
        can't leave a live Chromium subtree for SIP to walk into at quit. See
        :mod:`core.webengine_shutdown` and issue #38."""
        # Forgotten first: a page that goes answers what it was still asked
        # (:meth:`set_appearance`), and that must not load it again.
        view, self._web_view = self._web_view, None
        drain_web_view(view)

    def reject(self) -> None:  # noqa: D102
        self._teardown_webengine()
        super().reject()

    def closeEvent(self, event) -> None:  # noqa: N802
        self._teardown_webengine()
        super().closeEvent(event)
