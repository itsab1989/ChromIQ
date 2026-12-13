"""A chosen scenario always loads its settings, and says when they were changed.

Basti, 2026-12-13 (4.3.107, with the printer tick removed):

1. Choosing an entry in "Usage scenario" ALWAYS loads that scenario's
   settings, coming back from the printer scenario too. One rule, no
   exception.
2. The entry stays chosen when the user changes a setting the scenario sets,
   so the window keeps its mode (title, rows, -ua, the printer path). There is
   no "Custom" entry.
3. While the settings differ from the chosen scenario's own, one short line
   says so, with a link "Use the scenario's settings again" that applies them.
   The line is derived from the values on screen, so it also goes when a
   value is set back by hand, and it adds no row while nothing differs.
"""
from __future__ import annotations

import itertools
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication                         # noqa: E402

from core.settings import DEFAULTS                               # noqa: E402
from ui.dialogs import scanner_colprof as sc                     # noqa: E402

REPO = Path(__file__).resolve().parent.parent
PROBE = REPO / "tests" / "scenario_changed_line_probe.py"
LINE = "You have changed settings from this scenario's defaults."
LINK = "Use the scenario's settings again"


class _FakeSettings:
    def __init__(self, **overrides):
        self._store = {**DEFAULTS, **overrides}
        if not self._store.get("custom_output_path"):
            self._store["custom_output_path"] = tempfile.mkdtemp(
                prefix="chromiq-cs-")

    def get(self, key, default=None):
        return self._store.get(key, default)

    def set(self, key, value):
        self._store[key] = value


@pytest.fixture(scope="module")
def _app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def dlg(_app):
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    d = ScannerProfileDialog(object(), _FakeSettings())
    yield d
    d.deleteLater()


def _three(d):
    return {"ptype": d._ptype.currentData(), "quality": d._pq.currentData(),
            "wp_mode": str(d._adv_vals.get("wp_mode", sc.WP_MODE_DEFAULT))}


def _own(key):
    """What choosing *key* loads with nothing loaded (no patch count)."""
    if key == sc.SCENARIO_EVERYDAY:
        return dict(sc.SETUP_EVERYDAY_UNKNOWN)
    return sc.scenario_setup(key, None)


def _line_shown(d):
    n = d._scenario_note
    return n.isVisibleTo(d) and LINE in n.text()


def _change_quality(d, q="m"):
    d._pq.setCurrentIndex(d._pq.findData(q))


# ------------------------------------------- 1. a choice always loads it
PAIRS = list(itertools.permutations(
    (sc.SCENARIO_EVERYDAY, sc.SCENARIO_INSTRUMENT, sc.SCENARIO_PRINTER), 2))


@pytest.mark.parametrize("first,then", PAIRS,
                         ids=[f"{a}-to-{b}" for a, b in PAIRS])
@pytest.mark.parametrize("changed", [False, True], ids=["as-set", "changed"])
def test_choosing_an_entry_always_loads_its_settings(dlg, first, then, changed):
    dlg._select_scenario(first)
    if changed:
        _change_quality(dlg, "l")
    dlg._select_scenario(then)
    assert dlg._lit_scenario() == then
    assert dlg._printer_mode() == (then == sc.SCENARIO_PRINTER)
    if then != sc.SCENARIO_PRINTER:
        assert _three(dlg) == _own(then)
        assert not _line_shown(dlg)


@pytest.mark.parametrize("back", [sc.SCENARIO_EVERYDAY, sc.SCENARIO_INSTRUMENT])
def test_coming_back_from_the_printer_entry_loads_it_too(dlg, back):
    """Also when the bucket was on that very scenario with a hand change."""
    dlg._select_scenario(back)
    _change_quality(dlg, "l")
    assert _line_shown(dlg)
    dlg._select_scenario(sc.SCENARIO_PRINTER)
    dlg._select_scenario(back)
    assert _three(dlg) == _own(back)
    assert not _line_shown(dlg)


# ---------------------------------- 2. a change keeps the entry and the mode
def test_a_change_shows_the_line_and_keeps_the_entry_and_mode(dlg):
    dlg._select_scenario(sc.SCENARIO_INSTRUMENT)
    title, cmd = dlg.windowTitle(), dlg._cmd_preview.text()
    assert not dlg._scenario_note.isVisibleTo(dlg)   # no row while it matches
    _change_quality(dlg, "m")
    assert _line_shown(dlg)
    assert LINK in dlg._scenario_note.text()
    assert 'href="scenario-again"' in dlg._scenario_note.text()
    assert "—" not in dlg._scenario_note.text()
    # which settings differ is said on hover
    assert "Quality" in dlg._scenario_note.toolTip()
    assert dlg._lit_scenario() == sc.SCENARIO_INSTRUMENT
    assert dlg.windowTitle() == title
    assert not dlg._printer_mode()
    assert "-ua" in dlg._cmd_preview.text() and "-qm" in dlg._cmd_preview.text()
    assert cmd.replace("-qh", "-qm") == dlg._cmd_preview.text()


def test_the_link_restores_the_settings_and_hides_the_line(dlg):
    dlg._select_scenario(sc.SCENARIO_INSTRUMENT)
    _change_quality(dlg, "m")
    dlg._ptype.setCurrentIndex(dlg._ptype.findData("l"))
    assert _line_shown(dlg)
    dlg._scenario_note.linkActivated.emit("scenario-again")   # the real signal
    assert _three(dlg) == _own(sc.SCENARIO_INSTRUMENT)
    assert not dlg._scenario_note.isVisibleTo(dlg)
    assert dlg._lit_scenario() == sc.SCENARIO_INSTRUMENT
    assert not dlg._printer_mode()


def test_setting_the_value_back_by_hand_hides_the_line(dlg):
    dlg._select_scenario(sc.SCENARIO_INSTRUMENT)
    _change_quality(dlg, "m")
    assert _line_shown(dlg)
    _change_quality(dlg, "h")
    assert not dlg._scenario_note.isVisibleTo(dlg)


def test_the_printer_mode_never_changes_through_it(dlg):
    dlg._select_scenario(sc.SCENARIO_PRINTER)
    title = dlg.windowTitle()
    _change_quality(dlg, "l")
    # the printer scenario sets nothing, so nothing can differ from it
    assert not _line_shown(dlg)
    dlg._on_scenario_note_link("scenario-again")
    assert dlg._printer_mode() and dlg.windowTitle() == title
    assert dlg._pq.currentData() == "l"
    # and the measuring entry keeps -ua through a change and the link
    dlg._select_scenario(sc.SCENARIO_INSTRUMENT)
    _change_quality(dlg, "m")
    dlg._on_scenario_note_link("scenario-again")
    assert not dlg._printer_mode()
    assert "-ua" in dlg._cmd_preview.text()


def test_only_the_values_the_scenario_sets_are_compared(dlg):
    dlg._select_scenario(sc.SCENARIO_INSTRUMENT)
    dlg._prof_name.setText("My scanner, measuring")
    assert not dlg._scenario_note.isVisibleTo(dlg)


def test_saved_settings_still_open_as_before(_app):
    """A saved measuring bucket whose quality differs opens with those values
    and the entry chosen (nothing re-applied on open); the line says so."""
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    cfg = {"chart": {"main": {"ptype": "x", "quality": "m", "description": ""},
                     "adv": {"wp_mode": "ua"}, "scenario": "instrument"}}
    d = ScannerProfileDialog(object(),
                             _FakeSettings(scanner_colprof_configs=cfg))
    try:
        assert d._lit_scenario() == sc.SCENARIO_INSTRUMENT
        assert _three(d) == {"ptype": "x", "quality": "m", "wp_mode": "ua"}
        assert _line_shown(d)
    finally:
        d.deleteLater()


# ------------------------------------------------ 3. at the 1079-px cap
def _probe(lang, out):
    done = subprocess.run(
        [sys.executable, str(PROBE), lang, str(out)], cwd=str(REPO),
        capture_output=True, text=True, encoding="utf-8", timeout=240,
        env={**os.environ, "QT_QPA_PLATFORM": "offscreen",
             "PYTHONIOENCODING": "utf-8"})
    assert done.returncode == 0, done.stderr[-2500:]
    return json.loads(done.stdout.strip().splitlines()[-1])


@pytest.mark.parametrize("lang", ["en", "de", "fr", "pl"])
def test_the_line_is_at_most_two_lines_and_overlaps_nothing(tmp_path, lang):
    res = _probe(lang, tmp_path)
    assert res["window_h"] == 934
    assert not res["shown_before"], res
    assert res["shown"], res
    assert res["lines"] <= 2.2, res
    assert res["overlaps"] == [], res
    assert not res["shown_after_link"], res
    assert res["overlaps_after_link"] == [], res
