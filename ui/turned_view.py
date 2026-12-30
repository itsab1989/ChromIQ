"""The chart turned by a quarter turn on Measure and Create Chart: the strips lie across, as on the ruler board.

Only the picture turns (`TiffPreview.set_view_rotation`): the files, the print and every value measured from the page
stay as they are. Upright is the default; a round button turns it (`ui.turn_button`). The choice is remembered in the
app's settings, for each of the two tabs and separately for pages in portrait and in landscape format (a portrait page
grows when it is turned, a landscape page mostly shrinks). It is a view choice of the window like
`measure_strip_times_hidden`, never part of a target or a preset. Print Chart stays upright.

LEFT, RIGHT, TOP AND BOTTOM always mean the upright page, as it is printed: the margins, the warnings, the pointer's
distances. On Create Chart, where they matter, the edges of a turned page carry their names (`ui.edge_names`) and
"Measured from Preview" says it in one line.

WHICH CHARTS. The strips decide, not the paper: a chart whose strips run down the page and are read by hand in one
movement. Table charts, the i1iSis, the FD-9 and the Spectro 100xy have their own view, the CR30 and the SpectroScan
have no strip movement; for them there is no button and nothing here turns anything.

WHICH WAY. The clip border goes to the top, where the ruler board's clip holds the paper: clockwise, and anticlockwise
for a chart whose clip border is on the right. It is the rule of the turned i1Profiler files
(`workflow.i1profiler_turned.turn_for`), asked there and not repeated here.
"""
from __future__ import annotations

import logging
from pathlib import Path

from PyQt6.QtCore import QObject, Qt, pyqtSignal

log = logging.getLogger(__name__)

#: AppSettings: the strips lie across on that tab; each with "_portrait" or "_landscape" behind it.
MEASURE, CREATE = "measure_chart_turned", "create_chart_turned"


def page_format(paths) -> str:
    """"landscape" for a page wider than it is high, else "portrait"."""
    try:
        from PIL import Image
        with Image.open(list(paths)[0]) as im:
            return "landscape" if im.width > im.height else "portrait"
    except Exception:  # noqa: BLE001 - no page, or not one yet
        return "portrait"


def turn_of(paths) -> int:
    """The angle that lays the strips of the chart with the pages *paths* across: 90 (clockwise) or 270; 0 for a chart
    that is never turned by hand. Never raises."""
    try:
        from workflow import print_frame
        from workflow.hand_strips import reads_strips_by_hand
        from workflow.i1profiler_turned import ANTICLOCKWISE, read_layout, turn_for
        from workflow.layout_engine import page_frame
        paths = list(paths)
        ti2 = print_frame.chart_ti2_of_page(paths[0]) if paths else None
        if ti2 is None or page_frame.chart_frame(ti2) == page_frame.LANDSCAPE:
            return 0
        name = instrument_of(ti2)
        if not name or not reads_strips_by_hand(name):
            return 0
        return 270 if turn_for(read_layout(ti2)[1]) == ANTICLOCKWISE else 90
    except Exception:  # noqa: BLE001 - a display aid never breaks a load
        log.debug("turned view: chart not judged", exc_info=True)
        return 0


def instrument_of(ti2) -> str:
    """The chart's ``TARGET_INSTRUMENT``, or ""."""
    import re
    head = Path(ti2).read_bytes().split(b"BEGIN_DATA_FORMAT", 1)[0].decode("utf-8", "replace")
    m = re.search(r'^TARGET_INSTRUMENT\s+"([^"]*)"', head, re.M)
    return m[1] if m else ""


class TurnedView(QObject):
    """The turned view of one preview. *settings* holds the person's choice, under *name* (`MEASURE`, `CREATE`)."""

    changed = pyqtSignal()          #: the person turned the view
    keeps_the_corner = False        #: its button has the corner, the fold's stands beside it

    def __init__(self, preview, settings, name: str = MEASURE) -> None:
        super().__init__(preview)
        self.preview, self._settings, self._name = preview, settings, name
        self._format = "portrait"
        self._turn = 0
        self._other = preview.rotation_rule()       # the FD-9's own, where there is one
        preview.set_rotation_rule(self._rule)

    def _rule(self, paths) -> int:
        """Asked by the preview at every load and every `refresh_view_rotation`."""
        self._turn = turn_of(paths)
        if self._turn:
            self._format = page_format(paths)
            return self._turn if self.wanted() else 0
        return self._other(paths) if self._other is not None else 0

    @property
    def setting(self) -> str:
        """The setting that belongs to the page on screen."""
        return f"{self._name}_{self._format}"

    def wanted(self) -> bool:
        return bool(self._settings.get(self.setting, False))

    def available(self) -> bool:
        """The chart on screen can be shown both ways."""
        return bool(self._turn) and bool(self.preview._pages)

    def is_turned(self) -> bool:
        return self.available() and self.preview.view_rotation() == self._turn

    def toggle(self) -> None:
        """The other way round. Nothing is sent to the reader, and the keyboard stays where it is."""
        self._settings.set(self.setting, not self.wanted())
        self.preview.refresh_view_rotation()
        self.changed.emit()

    def key(self, key) -> "str | None":
        """What Up and Down send while the strips lie across: "f" (next strip) or "b" (previous), or None. Strip A is
        the top row of a chart turned clockwise and the bottom one of a chart turned anticlockwise."""
        if not self.is_turned() or key not in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            return None
        return "f" if (key == Qt.Key.Key_Down) == (self._turn == 90) else "b"


def install(tab) -> TurnedView:
    """The turned view of the Measure tab."""
    from ui.side_times_panel import BarsBeside
    from ui.turn_button import TurnButton
    view = TurnedView(tab._preview, tab._settings)
    view.keeps_the_corner = True
    view.bars = BarsBeside(tab, view)
    view.button = TurnButton(view, view.preview)
    return view


def install_on_create_chart(tab) -> TurnedView:
    """The turned view of the Create Chart tab: no bars and no keys, but the names of the page's edges."""
    from ui.edge_names import EdgeNames
    from ui.turn_button import TurnButton
    view = TurnedView(tab._preview, tab._settings, CREATE)
    view.names = EdgeNames(view, tab._margin_panel)
    view.button = TurnButton(view, view.preview)
    return view
