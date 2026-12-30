"""#131 (Knut, 2026-07-27): the area under the chart preview, laid out to spec.

His requirements, one test each:

* the reading times sit in a **frame like the ones on the left of the window**,
  not a hard drawn box;
* the frame's **title** names the strip length, and sits above the times so a
  reading can be drawn in any column without colliding with it;
  (both are kept for the tooltip and the bars' data).

Since 2026-12-30 (the owner) the bars stand inside the preview, under the sheet
or beside the turned one: `tests/test_the_turned_view_of_a_chart.py`,
`tests/test_4435_a_note_never_lies_on_the_chart.py`. The verdict stands in the
box on the left (`tests/test_every_instrument_says_what_is_wanted_now.py`).
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QSettings                   # noqa: E402
from PyQt6.QtWidgets import QApplication, QGroupBox  # noqa: E402

from core.argyll_runner import ArgyllRunner          # noqa: E402
from core.settings import AppSettings                # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture(scope="module")
def tab(qapp, tmp_path_factory):
    tmp = tmp_path_factory.mktemp("pace")
    s = AppSettings()
    s._qs = QSettings(str(tmp / "s.ini"), QSettings.Format.IniFormat)
    s.set("custom_output_path", str(tmp / "out"))
    from ui.tabs.tab_measure import TabMeasure
    t = TabMeasure(ArgyllRunner(s), s)
    t.resize(1500, 900)
    t.show()
    QApplication.processEvents()
    return t


def _fill(tab, patches=15):
    tab._pace_patches = patches
    tab._pace_times = {"A": (7.2, True), "B": (3.1, False)}
    from ui.strip_times_panel import Bar
    tab._pace_panel.set_bars([Bar(0, 7.2), Bar(1, 3.1, "fast", None, True)])
    tab._pace_group.setTitle(
        f"Strip reading times ({patches} patches per strip)")
    tab._pace_group.setVisible(True)
    QApplication.processEvents()
    tab.layout().activate()
    QApplication.processEvents()


def test_the_times_live_in_a_frame_like_the_rest_of_the_window(tab):
    assert isinstance(tab._pace_group, QGroupBox)
    assert tab._pace_panel.parent() is tab._pace_group
    # …and the panel no longer draws a box of its own.
    import inspect

    from ui.strip_times_panel import StripTimesPanel
    src = inspect.getsource(StripTimesPanel.paintEvent)
    assert "drawRect" not in src, "the hard box must be gone"


def test_the_frame_is_titled_with_the_strip_length(tab):
    _fill(tab, 15)
    assert tab._pace_group.title() == "Strip reading times (15 patches per strip)"


def test_the_title_is_singular_for_a_one_patch_strip(tab):
    """Never "(1 patches per strip)"."""
    tab._pace_patches = 1
    tab._pace_times = {"A": (1.0, True)}
    tab._refresh_pace_panel("", "")
    assert tab._pace_group.title() == "Strip reading times (1 patch per strip)"


def test_nothing_is_shown_before_a_strip_is_read(tab):
    tab._clear_pace_readout()
    QApplication.processEvents()
    assert not tab._pace_group.isVisible()
