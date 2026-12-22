"""4.3.122, faults of the walkthroughs: "Add patches" jumped once after it opened, "Hide 3D preview" left
the window off centre, and the Measure tab's log named a tab that is not there."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from PyQt6.QtCore import QPoint, QRect
from PyQt6.QtWidgets import QDialog

from ui.dialogs import ti2_relayout_dialog as R
from ui.tabs.tab_measure import TabMeasure


def _folding_class():
    return next(c for c in vars(R).values() if isinstance(c, type) and "_middle_to_keep" in vars(c))


def test_hiding_the_preview_gives_the_middle_back_unless_the_window_was_moved():
    c = _folding_class()
    w = SimpleNamespace(pos=lambda: QPoint(330, 60), frameGeometry=lambda: QRect(330, 60, 1364, 838),
                        _kept_middle=None)
    own = QRect(330, 60, 1364, 838).center()
    assert c._middle_to_keep(w) == own
    w._kept_middle = (QPoint(1100, 500), QPoint(330, 60))       # moved in at the screen's edge
    assert c._middle_to_keep(w) == QPoint(1100, 500)
    w._kept_middle = (QPoint(1100, 500), QPoint(300, 60))       # the person moved it since
    assert c._middle_to_keep(w) == own


def test_the_window_is_seen_only_at_its_full_height(monkeypatch):
    c = _folding_class()
    did = []
    w = SimpleNamespace(
        _cube_panel=SimpleNamespace(setVisible=lambda v: None, ensure_view=lambda: did.append("view")),
        _cube_shown=False, setWindowOpacity=lambda o: did.append(o), show=lambda: did.append("show"),
        _fit_content_min_height=lambda: did.append("height"), pos=lambda: QPoint(0, 0))
    monkeypatch.setattr(R, "super", lambda *a: SimpleNamespace(exec=lambda: did.append("exec")),
                        raising=False)
    monkeypatch.setattr("ui.window_place.home_window", lambda _w: None)
    for shown in (False, True):
        w._cube_shown = shown
        did.clear()
        c.exec(w)
        assert did == [0.0, "show", "view", "height", 1.0, "exec"]
    # and it is seen in any case
    w._fit_content_min_height = lambda: 1 / 0
    did.clear()
    with pytest.raises(ZeroDivisionError):
        c.exec(w)
    assert did[-1] == 1.0
    assert issubclass(c, QDialog) or c.__name__.startswith("_")


def test_a_window_that_grows_to_its_content_is_centred_at_once(monkeypatch):
    """The new minimum height already makes it grow, so "is it lower?" was asked too late."""
    c, did, h = _folding_class(), [], [754]
    column = SimpleNamespace(sizeHint=lambda: SimpleNamespace(height=lambda: 700))
    w = SimpleNamespace(
        _fit_content_height=True, layout=lambda: SimpleNamespace(activate=lambda: None), screen=lambda: None,
        _scroll=SimpleNamespace(widget=lambda: column, viewport=lambda: SimpleNamespace(height=lambda: h[0] - 154)),
        height=lambda: h[0], width=lambda: 904, setMinimumHeight=lambda n: h.__setitem__(0, max(h[0], n)),
        resize=lambda _w, n: h.__setitem__(0, n))
    monkeypatch.setattr(R.QApplication, "primaryScreen", lambda: None)
    monkeypatch.setattr("ui.window_place.centre_now", lambda _d: did.append(h[0]))
    c._fit_content_min_height(w)
    assert did == [854]
    c._fit_content_min_height(w)                        # high enough: it is left where it is
    assert did == [854]


@pytest.mark.parametrize("on, tab", [(False, "4. Build Profile"), (True, "4. Calibration & Profiling")])
def test_the_log_names_the_tab_that_is_there(on, tab):
    me = SimpleNamespace(_settings={"calibration_mode": on})
    for name in ("_calibration_options_on", "_profile_tab_label", "_next_step_profile_text",
                 "_saved_go_on_text"):
        setattr(me, name, getattr(TabMeasure, name).__get__(me))
    assert f"'{tab}'" in me._next_step_profile_text()
    assert me._saved_go_on_text(False).endswith(f"go to the “{tab}” tab and press “Build Profile”.")
    assert me._saved_go_on_text(True).endswith(f"go to the “{tab}” tab and press “Create Calibration File”.")
    assert "calibration file" in me._saved_go_on_text(True)
