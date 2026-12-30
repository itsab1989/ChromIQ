"""WITH THE BLACK AND WHITE MODE BETA OFF, CHROMIQ IS WHAT IT WAS (4.3.138).

1. A child process builds the real main window and Preferences with the Beta
   off, from fresh settings and from what a user leaves behind who had it on:
   no list names it but its own row in Preferences.
2. A layout without the mark hands the engine, the side file and the picture
   file exactly what it did.
3. The files outside the Beta's own modules that name it are pinned.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent

PROBE = r"""
import json, os, sys
sys.path.insert(0, os.environ["CHROMIQ_ROOT"])
from PyQt6.QtWidgets import (QAbstractButton, QApplication, QComboBox, QLabel)
from PyQt6.QtGui import QAction
app = QApplication([])
from ui.styles import WinButtonLayoutStyle
app.setStyle(WinButtonLayoutStyle("Fusion"))
from core.numeric_locale import pin_c_numeric_locale
pin_c_numeric_locale()
from core.settings import AppSettings
s = AppSettings()
s.set("custom_output_path", os.environ["CHROMIQ_PROBE_OUT"])
s.set("restore_last_session", False)
s.set("session_project", "")
on = os.environ["CHROMIQ_PROBE"] == "on"
if os.environ["CHROMIQ_PROBE"] == "stale":
    s.set("bw_mode_hide_chart_info", True)
s.set("bw_mode_beta", on)
from workflow.bw_mode.support import latch_from
assert latch_from(s) is on
from ui.main_window import MainWindow
win = MainWindow(s)
from ui.dialogs.settings_dialog import SettingsDialog
dlg = SettingsDialog(s, win)
texts = []
for top in (win, dlg):
    for combo in top.findChildren(QComboBox):
        for i in range(combo.count()):
            texts.append([type(top).__name__, combo.itemText(i)])
    for kind in (QAbstractButton, QLabel, QAction):
        for w in top.findChildren(kind):
            texts.append([type(top).__name__, w.text()])
from ui.tabs.tab_chart import BUILTIN_PRESET_GROUPS
print("PROBE" + json.dumps({
    "texts": sorted(texts), "groups": [h for h, _e in BUILTIN_PRESET_GROUPS],
    "loaded": sorted(m for m in sys.modules
                     if m.startswith("workflow.bw_mode"))}))
os._exit(0)
"""


def _probe(tmp_path, what):
    d = tmp_path / what
    d.mkdir()
    env = dict(os.environ, CHROMIQ_ROOT=str(ROOT), QT_QPA_PLATFORM="offscreen",
               CHROMIQ_SETTINGS_FILE=str(d / "settings.ini"),
               CHROMIQ_PROBE_OUT=str(tmp_path / "out"), CHROMIQ_PROBE=what)
    try:
        r = subprocess.run([sys.executable, "-c", PROBE], capture_output=True,
                           text=True, encoding="utf-8", errors="replace",
                           env=env, cwd=str(d), timeout=600)
    except subprocess.TimeoutExpired:
        pytest.fail("the probe did not finish building the window in 600 s")
    line = next((ln for ln in r.stdout.splitlines() if ln.startswith("PROBE")),
                None)
    assert line, f"probe failed (exit {r.returncode}):\n{r.stderr[-3000:]}"
    return json.loads(line[len("PROBE"):])


def test_the_real_window_shows_none_of_it_while_off(tmp_path):
    off, stale, on = (_probe(tmp_path, w) for w in ("off", "stale", "on"))
    pat = re.compile("black and white mode|black-and-white mode", re.I)
    named = {t[1] for t in off["texts"] if pat.search(t[1])}
    # its own row in Preferences > Beta, and nothing else
    assert named == {"Pictures in the printer's own black and white mode "
                     "(beta)"}
    assert stale == off
    assert "Black and white mode" not in off["groups"]
    assert "Black and white mode" in on["groups"]        # the probe can see it
    assert len({t[1] for t in on["texts"] if pat.search(t[1])}) > 1
    assert set(off["loaded"]) <= {"workflow.bw_mode", "workflow.bw_mode.charts",
                                  "workflow.bw_mode.support"}


def test_a_layout_without_the_mark_says_nothing_new(tmp_path):
    from workflow.layout_engine import presets
    from workflow.layout_engine.chart import build_chart
    import tifffile
    for code, paper in (("i1", "A4"), ("CM", "A4"), ("CR30", "Letter")):
        r = presets.default_recipe(code, paper)
        assert "bw_mode" not in r.to_dict()
        assert "bw_mode" not in r.build_kwargs()
    ti1 = ROOT / "assets/charts/bw_mode/greys51x3_rows17/chart.ti1"
    res = build_chart(str(ti1), tmp_path / "c", **r.build_kwargs())
    # an all-grey chart that is not one of these stays an ordinary chart
    assert res.bw_mode is False
    assert "bw_mode" not in presets.stored_recipe(r, res)
    with tifffile.TiffFile(sorted(tmp_path.glob("c*.tif"))[0]) as t:
        assert t.pages[0].iccprofile is None
    assert "bw_mode" not in (tmp_path / "c.ti2").read_text(encoding="utf-8")


#: Files outside `workflow/bw_mode/` that name the Beta. A new file here is a
#: new hook: make it ask the switch or the mark, then add it, in one commit.
OWN = ("workflow/bw_mode/", "ui/dialogs/bw_mode_help.py")
FILES_THAT_NAME_IT = {
    "ui/bw_profile.py",               # Build Profile's page for its charts
    "ui/bw_icc.py",                  # the install button of its two windows
    "ui/dialogs/bw_pictures_dialog.py",    # the window for the pictures
    "ui/tools_popup.py",              # its row, only while the Beta is on
    "ui/file_guide.py",               # its two places, only while it is on
    "ui/help_beta_notes.py",          # its help note and actions, only while on
    "ui/main_actions.py",             # shows those actions
    "ui/dialogs/welcome_dialog.py",   # places the note
    "core/run_delete.py",             # names the copies, where there are any
    "ui/dialogs/target_change_dialog.py",  # the same
    "ui/tabs/tab_check_refine.py",    # says there is nothing to check
    "workflow/chart_integrity.py",    # a new chart costs its profile too
    "core/file_manager.py",           # its three files (names only)
    "main.py",                        # latches the switch
    "core/beta_registry.py",          # the app log's header names the switch
    "core/session_header.py",         # ...and whether this session runs it
    "core/settings.py",               # its two defaults
    "ui/dialogs/settings_dialog.py",  # the row in Preferences > Beta
    "ui/dialogs/layout_options_panel.py",  # carries the mark while on
    "ui/tabs/tab_chart.py",           # the presets, their window, refusals
    "ui/tabs/tab_print.py",           # the notice and the held route
    "workflow/measurement_messages.py",   # M-BW-* (texts only)
    "workflow/chart_creator.py",      # the FD-9 chart's mark
    "workflow/fd9/chart.py",          # its Notes words and sRGB profile
    "workflow/layout_engine/chart.py",    # the mark, only if all greys
    "workflow/layout_engine/presets.py",  # the recipe's field
    "workflow/layout_engine/raster.py",   # the Notes words
}


def test_the_files_that_name_it_are_the_known_ones():
    pat = re.compile(r"bw_mode|BW_CTX|BW_PRESET")
    found = {"main.py"} if pat.search(
        (ROOT / "main.py").read_text(encoding="utf-8")) else set()
    for base in ("core", "ui", "workflow", "data"):
        for p in (ROOT / base).rglob("*.py"):
            rel = p.relative_to(ROOT).as_posix()
            if not rel.startswith(OWN) and pat.search(
                    p.read_text(encoding="utf-8", errors="ignore")):
                found.add(rel)
    assert found == FILES_THAT_NAME_IT, (
        f"new: {sorted(found - FILES_THAT_NAME_IT)}; gone: "
        f"{sorted(FILES_THAT_NAME_IT - found)}")
