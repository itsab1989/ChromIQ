"""The printer tick is gone; the usage scenario list is the only switch (4.3.107).

Basti, 2026-12-13, approved for 4.3.107: the checkboxes "Profile my printer
from this scan (scanner as the instrument)" and the camera Beta's "Profile my
printer from this photo (camera as the instrument)" duplicated the printer
entries of "Usage scenario: what is this profile for?", so they were removed.
Printer mode is still a state of the window (`_printer_on`), set only from the
list (and cleared by the switch to a bought target).

What this file holds the change to:

* no tick, in either Beta state, and no text naming it;
* its help is not lost: it moved under the (i) of the scanner profile row,
  the first row the printer scenario opens;
* nothing ever stored the tick (it was never saved), so a settings file
  written while it existed opens exactly as it did, and its printer bucket
  comes back when the printer scenario is chosen;
* leaving the printer scenario for the scenario the bucket was already on,
  with the user's own settings in it, applies nothing, as unticking did; a
  bucket ChromIQ fills itself, and any other scenario, behave as before;
* the colprof command line of every scenario is what the window built with
  the tick (recorded on screen from the 4.3.107 tree before the change).
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSettings                              # noqa: E402
from PyQt6.QtWidgets import QAbstractButton, QApplication       # noqa: E402

from core.settings import DEFAULTS                              # noqa: E402
from ui.dialogs import scanner_colprof as sc                    # noqa: E402

REPO = Path(__file__).resolve().parent.parent
OLD_INI = REPO / "tests" / "data" / "scanner_settings_saved_with_the_printer_tick.ini"

#: colprof's arguments per scenario, read off the window on screen (English,
#: 934 px) from the tree with the tick, 2026-12-13. The gamut path is
#: reduced to its file name: it is the host's ArgyllCMS ref folder.
BEFORE = {
    sc.SCENARIO_EVERYDAY: "colprof -v -D <chart name> scanner -as -qm -bn -A "
                          "ChromIQ -M <chart name> scanner <measurements>",
    sc.SCENARIO_INSTRUMENT: "colprof -v -D <chart name> scanner -ax -qh -bn -A "
                            "ChromIQ -M <chart name> scanner -ua <measurements>",
    sc.SCENARIO_PRINTER: "colprof -v -D <chart name> scanner -al -qm -A ChromIQ "
                         "-M <chart name> scanner -S ClayRGB1998.icm "
                         "<measurements>",
}


class _FakeSettings:
    def __init__(self, **overrides):
        self._store = {**DEFAULTS, **overrides}
        if not self._store.get("custom_output_path"):
            self._store["custom_output_path"] = tempfile.mkdtemp(
                prefix="chromiq-pt-")

    def get(self, key, default=None):
        return self._store.get(key, default)

    def set(self, key, value):
        self._store[key] = value


@pytest.fixture(scope="module")
def _app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(params=[False, True], ids=["camera-beta-off", "camera-beta-on"])
def beta(request):
    from workflow.camera_printer import support
    support.set_enabled_for_this_process(request.param)
    yield request.param
    support.set_enabled_for_this_process(None)


def _open(settings=None):
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    return ScannerProfileDialog(object(), settings or _FakeSettings())


def _cmd(d) -> str:
    import re
    return re.sub(r"-S (.+?\.ic[cm])",
                  lambda m: "-S " + Path(m.group(1)).name,
                  d._cmd_preview.text())


def _texts(d):
    return [b.text() for b in d.findChildren(QAbstractButton)]


# ------------------------------------------------------------- no tick
def test_there_is_no_printer_tick_in_any_scenario(_app, beta):
    d = _open()
    try:
        assert not hasattr(d, "_printer_cb")
        keys = d._scenario_keys()
        for key in keys:
            d._select_scenario(key)
            assert not [t for t in _texts(d) if "my printer from this" in t], key
    finally:
        d.deleteLater()


def test_the_tick_labels_are_out_of_the_catalogue():
    import json
    de = json.loads((REPO / "data" / "i18n" / "de.json").read_text("utf-8"))
    assert "Profile my printer from this scan (scanner as the instrument)" \
        not in de
    assert "Profile my printer from this photo (camera as the instrument)" \
        not in de
    from ui.dialogs import camera_printer_help as H
    assert not hasattr(H, "camera_printer_checkbox")


def test_no_user_text_points_at_the_tick():
    """Help, log lines and labels in the scanner window's modules."""
    import ast
    files = ["ui/dialogs/scanin_dialog.py", "ui/dialogs/scanner_colprof.py",
             "ui/dialogs/scanin_camera_printer.py",
             "ui/dialogs/camera_printer_help.py", "ui/dialogs/welcome_dialog.py"]
    bad = []
    for f in files:
        tree = ast.parse((REPO / f).read_text("utf-8"))
        for n in ast.walk(tree):
            if (isinstance(n, ast.Call) and getattr(n.func, "id", "") == "tr"
                    and n.args and isinstance(n.args[0], ast.Constant)):
                s = n.args[0].value
                if ("Profile my printer from this" in s
                        or "beside the tick" in s
                        or "with the tick off" in s):
                    bad.append((f, s[:80]))
    assert bad == []


# ------------------------------------------------------ the help moved
def test_the_ticks_help_is_under_the_scanner_profile_row(_app):
    d = _open()
    try:
        title, body = d._printer_prof_tip._title, d._printer_prof_tip._body
        assert title == "Scanner profile"
        assert body.startswith("The profile for THIS scanner")
        assert "**Printer profile from a scan**" in body
        assert ("The usage scenario “A profile for my printer, measured with "
                "this scanner” builds a profile for your PRINTER") in body
        for part in ("**How it works:**", "**What you need first:**",
                     "**Honest expectations:**", "**Good to know:**"):
            assert part in body
        # and it comes back after the camera printer entry borrowed the row
        assert d._printer_prof_words[2] == (title, body)
    finally:
        d.deleteLater()


# ------------------------------------------ settings saved with the tick
def _old_store():
    q = QSettings(str(OLD_INI), QSettings.Format.IniFormat)
    cfg = q.value("scanner_colprof_configs")
    assert cfg["printer"]["scenario"] == "printer"     # the real old file
    return _FakeSettings(scanner_colprof_configs=cfg)


def test_a_settings_file_saved_with_the_tick_opens_as_it_did(_app):
    """Saved with "Save as Defaults" in printer mode on the tree WITH the
    tick; reopened there it opened on the chart side, everyday scenario,
    printer mode off (recorded on screen), and so it does now."""
    d = _open(_old_store())
    try:
        assert not d._printer_mode()
        assert d._active_ctx == "chart"
        assert d._lit_scenario() == sc.SCENARIO_EVERYDAY
        assert d.windowTitle() == "Build profile with scanner or camera"
        assert _cmd(d) == BEFORE[sc.SCENARIO_EVERYDAY]
        d._select_scenario(sc.SCENARIO_PRINTER)
        assert d._printer_mode() and d._active_ctx == "printer"
        assert d.windowTitle() == "Build printer profile"
        assert d._run_btn.text() == "Build printer profile"
        assert d._chart_label.text() == "Chart you printed (.ti2):"
        assert _cmd(d) == BEFORE[sc.SCENARIO_PRINTER]
    finally:
        d.deleteLater()


def test_every_scenario_builds_the_command_it_built_with_the_tick(_app):
    d = _open()
    try:
        for key in (sc.SCENARIO_EVERYDAY, sc.SCENARIO_INSTRUMENT,
                    sc.SCENARIO_PRINTER, sc.SCENARIO_EVERYDAY,
                    sc.SCENARIO_PRINTER, sc.SCENARIO_INSTRUMENT):
            d._select_scenario(key)
            assert _cmd(d) == BEFORE[key], key
            assert d._printer_mode() == (key == sc.SCENARIO_PRINTER)
            assert d._printer_box.isVisibleTo(d) == d._printer_mode()
            assert d._byo_row_w.isVisibleTo(d) == d._printer_mode()
    finally:
        d.deleteLater()


# --------------------------------------------- leaving the printer scenario
def test_leaving_printer_for_the_same_scenario_keeps_the_users_settings(_app):
    """What unticking did: the bucket comes back as it was left."""
    d = _open()
    try:
        d._select_scenario(sc.SCENARIO_INSTRUMENT)
        i = d._pq.findData("m")
        d._pq.setCurrentIndex(i)                      # the user's own change
        assert "chart" in d._touched_ctx
        d._select_scenario(sc.SCENARIO_PRINTER)
        d._select_scenario(sc.SCENARIO_INSTRUMENT)
        assert d._pq.currentData() == "m", "the user's change was overwritten"
        assert d._lit_scenario() == sc.SCENARIO_INSTRUMENT
    finally:
        d.deleteLater()


def test_leaving_printer_for_another_scenario_applies_it(_app):
    d = _open()
    try:
        d._select_scenario(sc.SCENARIO_EVERYDAY)
        d._pq.setCurrentIndex(d._pq.findData("l"))
        d._select_scenario(sc.SCENARIO_PRINTER)
        d._select_scenario(sc.SCENARIO_INSTRUMENT)
        assert (d._ptype.currentData(), d._pq.currentData()) == ("x", "h")
        assert _cmd(d) == BEFORE[sc.SCENARIO_INSTRUMENT]
    finally:
        d.deleteLater()


def test_a_bought_target_still_takes_printer_mode_off(_app):
    d = _open()
    try:
        d._select_scenario(sc.SCENARIO_PRINTER)
        d._mode_standard.setChecked(True)
        assert not d._printer_on and not d._printer_mode()
        assert d._switched_off_printer
        assert not d._scenario_enabled(sc.SCENARIO_PRINTER)
        assert not d._printer_box.isVisibleTo(d)
    finally:
        d.deleteLater()
