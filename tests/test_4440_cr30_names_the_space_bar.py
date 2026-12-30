"""CR30 (4.3.140): the space bar takes a reading once ChromIQ knows the white
tile, so a sentence that asks for one names it then. Before that, and without a
session, only the button takes a reading and only the button is named. Other
instruments never see it."""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest                                                     # noqa: E402
from PyQt6.QtWidgets import QLabel                                # noqa: E402

from tests.test_cr30_a_failed_reading_is_not_just_a_log_line import (  # noqa: E402
    REASON, _Tab, app)                                            # noqa: F401
from ui.tabs.tab_measure import TabMeasure                        # noqa: E402


class _Reader:
    def __init__(self, allowed):
        self.allowed = allowed

    def trigger_allowed(self):
        if self.allowed is None:
            raise OSError("gone")
        return self.allowed


class _T(_Tab):
    _on_cr30_rearmed = TabMeasure._on_cr30_rearmed

    def __init__(self, reader, cr30=True):
        super().__init__()
        self._cr30_reader = reader
        self._calm_subtext = QLabel("", self)
        self._ti1_path = None
        self.cr30 = cr30

    def _chart_is_cr30(self):
        return self.cr30

    def _chart_file_for(self, _p):
        return None


#: a reader that may be asked, one that does not know the tile, no session,
#: and one that cannot answer
STATES = [(_Reader(True), True), (_Reader(False), False), (None, False),
          (_Reader(None), False)]


@pytest.mark.parametrize("reader,named", STATES)
def test_reading_a_patch_again(app, reader, named):          # noqa: F811
    tab = _T(reader)
    tab._on_cr30_rearmed("B7")
    said = tab._log.lines[-1]
    assert "B7" in said and "button on the instrument" in said
    assert ("space bar" in said) is named
    assert tab.flashed == [said]


@pytest.mark.parametrize("reader,named", STATES)
def test_a_reading_that_did_not_come_through(app, reader, named):  # noqa: F811
    tab = _T(reader)
    tab._on_cr30_read_failed("A3", REASON)
    try:
        window = " ".join(
            x.text() for x in tab._live_measure_windows[0].findChildren(QLabel))
        for said in (window, tab._log.lines[-1]):
            assert "A3" in said and REASON in said
            assert "button on the instrument" in said
            assert ("space bar" in said) is named
    finally:
        tab._close_measurement_windows()


@pytest.mark.parametrize("reader,named", STATES)
def test_the_line_at_the_top(app, reader, named):            # noqa: F811
    tab = _T(reader)
    TabMeasure._refresh_calm_subtext(tab)
    assert ("space bar" in tab._calm_subtext.text()) is named
    assert "button" in tab._calm_subtext.text()


def test_the_line_follows_the_session(app):                  # noqa: F811
    """It changes when the tile is known and goes back when the session ends."""
    reader = _Reader(False)
    tab = _T(reader)
    TabMeasure._refresh_calm_subtext(tab)
    reader.allowed = True
    TabMeasure._refresh_cr30_space_hint(tab)
    assert "space bar" in tab._calm_subtext.text()
    tab._cr30_reader = None
    TabMeasure._refresh_cr30_space_hint(tab)
    assert "space bar" not in tab._calm_subtext.text()


def test_another_instrument_gets_no_such_hint(app):          # noqa: F811
    tab = _T(_Reader(True), cr30=False)
    TabMeasure._refresh_calm_subtext(tab)
    assert tab._calm_subtext.text() == \
        "Scan each strip with a slow, steady motion."
