"""WITH i1iO SUPPORT OFF, CHROMIQ IS 4.3.32 (the i1iO table Beta, 2026-11-13).

The X-Rite i1iO table is a Beta in Preferences > Beta, off by default. Off,
there may be no i1iO in any list, no i1iO chart code loaded, no chart file read
to find out whether it is an i1iO chart, and no new key in any target's
meta.json. The nets of `docs/adding_an_instrument.md` section 9 ("Behind a
Beta switch, and off changes nothing") and checklist item 1.9 of
`docs/adding_an_instrument_checklist.md`, for the i1iO (the
fourth, a real project made on and opened off, is
`tests/test_i1io_off_stale_project.py`):

1. A child process builds the real main window and Preferences with the option
   off, from fresh settings and from settings a user leaves behind after
   turning it off, and reports every combo entry and every module loaded.
2. In this process, the Measure tab: an i1iO chart is refused at Start with
   M-I1IO-SUPPORT-OFF (never offered the name "repair"), and nothing reads a
   chart for the i1iO before that point.
3. The files outside the i1iO's own modules that name it are pinned.

And the one deliberate difference from 4.3.32, recorded here so it stays one:
an i1iO chart opened with the option off is refused with a window that names
the option, where 4.3.32 would have offered to "correct" its instrument name.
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


@pytest.fixture(autouse=True)
def i1io_beta_off():
    from workflow.i1io import support
    before = support._latched
    support.set_enabled_for_this_process(False)
    try:
        yield
    finally:
        support._latched = before


PROBE = r"""
import json, os, sys
sys.path.insert(0, os.environ["CHROMIQ_ROOT"])
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PyQt6.QtWidgets import QApplication, QComboBox, QWidget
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
if os.environ.get("CHROMIQ_PROBE_STALE"):
    # What a user leaves behind who made an i1iO chart with the Beta on and
    # then turned it off: Guided's Save as Defaults on the i1iO's sheet.
    s.set("chart_instrument", "IO2")
    s.set("chart_paper", "A4R")
from workflow.i1io.support import latch_from
assert latch_from(s) is False
from ui.main_window import MainWindow
win = MainWindow(s)
guided = win._tab_chart._paper_combo
papers = [str(guided.itemData(i)) for i in range(guided.count())]
paper = str(guided.currentData())
instrument = str(win._tab_chart._instr_combo.currentData())
from ui.dialogs.settings_dialog import SettingsDialog
dlg = SettingsDialog(s, win)
entries = []
for top in (win, dlg):
    for combo in top.findChildren(QComboBox):
        for i in range(combo.count()):
            entries.append([combo.itemText(i), str(combo.itemData(i))])
loaded = sorted(m for m in sys.modules if m.startswith("workflow.i1io"))
print("PROBE" + json.dumps({"entries": entries, "loaded": loaded,
                            "papers": papers, "paper": paper,
                            "instrument": instrument,
                            "beta_box": dlg._i1io_support_check.isChecked()}))
dlg.deleteLater(); win.close()
os._exit(0)
"""


def _probe(tmp_path, stale=False):
    tmp_path.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.pop("CHROMIQ_PROBE_STALE", None)
    env.update(CHROMIQ_ROOT=str(ROOT), QT_QPA_PLATFORM="offscreen",
               CHROMIQ_SETTINGS_FILE=str(tmp_path / "settings.ini"),
               CHROMIQ_PROBE_OUT=str(tmp_path / "out"))
    if stale:
        env["CHROMIQ_PROBE_STALE"] = "1"
    try:
        r = subprocess.run([sys.executable, "-c", PROBE], capture_output=True,
                           text=True, encoding="utf-8", errors="replace",
                           env=env, cwd=str(tmp_path), timeout=600)
    except subprocess.TimeoutExpired:
        pytest.fail("the probe did not finish building the window in 600 s "
                    "(a loaded machine, or a window waiting for an answer)")
    line = next((ln for ln in r.stdout.splitlines() if ln.startswith("PROBE")),
                None)
    assert line, f"probe failed (exit {r.returncode}):\n{r.stderr[-3000:]}"
    return json.loads(line[len("PROBE"):])


@pytest.mark.parametrize("stale", [False, True],
                         ids=["fresh settings", "stale i1iO settings"])
def test_the_real_window_offers_no_i1io_and_loads_none_of_its_code(
        tmp_path, stale):
    got = _probe(tmp_path / ("stale" if stale else "fresh"), stale)
    if stale:
        fresh = _probe(tmp_path / "fresh", False)
        assert got["papers"] == fresh["papers"]
        # The saved i1iO and its landscape sheet read as none.
        assert (got["instrument"], got["paper"]) == (
            fresh["instrument"], fresh["paper"]), (got, fresh)
    entries = [e for e in got["entries"]
               if e[1] == "IO2" or "i1iO" in e[0]]
    assert not entries, f"with i1iO support off a list offers it: {entries}"
    # Only the switch may be loaded (main() latches it; its package with it).
    extra = sorted(set(got["loaded"]) - {"workflow.i1io",
                                         "workflow.i1io.support"})
    assert not extra, f"i1iO modules loaded with the option off: {extra}"
    assert got["beta_box"] is False


def _i1io_chart(tmp_path, name="X-Rite i1iO"):
    ti2 = tmp_path / "iochart.ti2"
    ti2.write_text(
        "CTI2\n\n"
        'DESCRIPTOR "Argyll Calibration Target chart information 2"\n'
        f'TARGET_INSTRUMENT "{name}"\nCOLOR_REP "RGB"\n'
        "NUMBER_OF_FIELDS 8\nBEGIN_DATA_FORMAT\n"
        "SAMPLE_ID SAMPLE_LOC RGB_R RGB_G RGB_B XYZ_X XYZ_Y XYZ_Z\n"
        "END_DATA_FORMAT\nNUMBER_OF_SETS 1\nBEGIN_DATA\n"
        '1 "A1" 100 100 100 95 100 108\nEND_DATA\n', encoding="utf-8")
    ti2.with_suffix(".ti1").write_text(ti2.read_text(encoding="utf-8")
                                       .replace("CTI2", "CTI1", 1),
                                       encoding="utf-8")
    return ti2


@pytest.fixture
def tab(qapp, tmp_path):
    from PyQt6.QtCore import QSettings
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.tabs.tab_measure import TabMeasure

    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "app.ini"), QSettings.Format.IniFormat)
    s.set("custom_output_path", str(tmp_path / "out"))
    t = TabMeasure(ArgyllRunner(s), s)
    yield t
    t.close()
    t.deleteLater()


def test_an_i1io_chart_is_refused_at_start_with_the_beta_named(
        tab, tmp_path, monkeypatch):
    shown = []
    monkeypatch.setattr(tab, "_i1io_support_off_window",
                        lambda: shown.append("M-I1IO-SUPPORT-OFF"))
    monkeypatch.setattr(tab, "_i1io_not_yet_window", lambda: pytest.fail(
        "the 'not yet' window belongs to the option ON"))
    monkeypatch.setattr(tab, "_repair_target_instrument", lambda *a: pytest.fail(
        "an i1iO chart must not be offered a name 'correction'"))
    ti2 = _i1io_chart(tmp_path)
    tab.set_ti1_path(ti2.with_suffix(".ti1"))
    assert tab._blocked_by_unusable_target_instrument() is True
    assert shown == ["M-I1IO-SUPPORT-OFF"]


def test_the_start_reads_no_chart_for_the_i1io_while_off(tab, tmp_path,
                                                         monkeypatch):
    """The early i1iO check at the top of Start asks the switch first, and
    reads nothing while it is off."""
    import workflow.i1io.support as sup

    def asked(*_a, **_k):
        raise AssertionError("a chart was read for the i1iO with the Beta off")

    monkeypatch.setattr(sup, "chart_names_i1io", asked)
    tab.set_ti1_path(_i1io_chart(tmp_path).with_suffix(".ti1"))
    assert tab._refused_as_an_i1io_chart() is False


def test_the_layout_engine_knows_no_i1io_while_off(monkeypatch):
    from workflow.layout_engine import instruments
    monkeypatch.setitem(sys.modules, "workflow.i1io.chart", None)
    with pytest.raises(ValueError, match="unknown instrument"):
        instruments.build("IO2")
    with pytest.raises(ValueError, match="unknown instrument"):
        instruments.geom_from_build_kwargs({"instrument": "IO2",
                                            "paper": "A4R"})


def test_the_editor_flag_and_the_lists_are_4332s(qapp):
    """The shared label table names the i1iO (as it names the FD-9), and
    every list built from it leaves it out while the option is off: Guided,
    Manual's -i, the layout panel, the papers; the editor reads an i1iO
    chart's name as 4.3.32 did."""
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    from workflow.layout_engine.papers import list_papers
    from workflow.ti2_relayout import instrument_to_flag
    import ui.tabs.tab_chart as tc
    assert "IO2" not in dict(LayoutOptionsPanel.instruments())
    assert instrument_to_flag("X-Rite i1iO") == "i1"
    assert [p[0] for p in list_papers("IO2", for_engine=True)] == \
        [p[0] for p in list_papers("i1iSis-unknown", for_engine=True)]
    params = tc._without_choice(
        {"printtarg": [{"flag": "-i", "choices": ["i1", "IO2"],
                        "labels": ["a", "b"]}]}, "IO2")
    assert params["printtarg"][0]["choices"] == ["i1"]


def test_manuals_instrument_list_is_4332s_while_off(qapp, tmp_path):
    from PyQt6.QtCore import QSettings
    from core.argyll_runner import ArgyllRunner
    from core.file_manager import FileManager
    from core.settings import AppSettings
    from ui.tabs.tab_chart import TabChart
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "app.ini"), QSettings.Format.IniFormat)
    s.set("custom_output_path", str(tmp_path / "out"))
    tab = TabChart(ArgyllRunner(s), FileManager(s), s)
    try:
        params = tab._load_yaml_params()
        i = next(p for p in params["printtarg"] if p["flag"] == "-i")
        assert "IO2" not in i["choices"] and "i1iO" not in i["tooltip_body"]
        assert tab._instr_combo.findData("IO2") < 0
    finally:
        tab.deleteLater()


#: Files outside the i1iO's own modules that name it, each of which asks the
#: switch (`workflow.i1io.support`) before acting. A new file here is a new
#: hook: make it ask the switch, then add it, in the same commit.
I1IO_OWN = ("workflow/i1io/",)
HOOKED_FILES = {
    "ui/verify_mode_ui.py",          # F1a: an i1iO table chart only after i1io_enabled()
    "core/beta_registry.py",         # 4.3.50 A1: the app log's header names the switch
    "core/session_header.py",        # 4.3.50 A1: ...and whether this session runs it
    # the i1iO Measure Chart import route and the i1iSis guards (2026-11-15):
    # switch-gated, nothing opened while off
    "workflow/measurement_import.py",
    "core/file_manager.py",          # .i1io.json companion (no switch: a name)
    "core/settings.py",              # the switch's default
    "data/patch_db.py",              # the label; filtered by the switch
    "ui/tabs/tab_print.py",          # the load note; switch-gated
    "ui/tiff_preview.py",            # shown as on the table; 0 while off
    "ui/dialogs/ti2_relayout_dialog.py",  # the editor's page view: the
                                     # same turn; 0 while off
    "ui/dialogs/page_output_panel.py",  # the page-output Beta asks the
                                     # panel's `_i1io_chosen()` to turn an
                                     # i1iO custom page upright as the panel
                                     # does; False while i1iO support is off
    "workflow/measurement_report.py",  # names the i1iO; switch-gated
    "workflow/printer_edges.py",     # the crosses' boxes from .i1io.json
                                     # (review r3 m3); nothing read while off
    "workflow/overhang.py",          # the cut lines of a printed sheet of pieces
    "ui/file_guide.py",              # the printed sheets of a chart in pieces (Beta on)
    "main.py",                       # latches the switch
    "ui/dialogs/settings_dialog.py",  # the Beta row and its consent window
    "ui/dialogs/layout_options_panel.py",  # Manual's panel: its greying
    "ui/tabs/tab_chart.py",          # Guided entry, papers, carry, transfer
    "ui/tabs/tab_measure.py",        # the two Start windows
    # 4.3.138: the black and white charts for it, listed only while its own
    # Beta is on too (tests/test_bw_mode_charts.py)
    "workflow/bw_mode/charts.py",
    "workflow/chart_creator.py",     # engine-only; no stamp; its error words
    "workflow/chart_import.py",      # .i1io.json companion
    # only refuses: a chart with such a companion is drawn from its own
    # record or not at all, nothing else asks (4.3.128); off is proved by
    # test_4428_the_betas_off_change_no_pages.py
    "workflow/chart_pages.py",
    # the .pxf names "i1iO 2", i1Profiler's own name, for an i1iO chart
    # (coordinator, 2026-11-14); nothing read while off
    "workflow/chart_exports.py",
    # the turned export (its own Beta) says why an i1iO chart has no
    # matching i1Profiler chart yet; reached only for an "IO2" recipe
    "workflow/i1profiler_turned.py",
    "workflow/layout_engine/chart.py",
    # the gap bar of an i1iO chart laid out on i1Profiler's grid ("i1p"
    # spacers, 4.3.116 Beta): only a chart built with that value asks for it
    "workflow/layout_engine/contrast.py",
    # an i1iO measurement of i1Profiler's on several pages: each place checked
    # against the dealt grid (4.3.116 Beta), asked only for an i1iO file
    "workflow/reference_convert.py",
    "workflow/layout_engine/instruments.py",
    "workflow/layout_engine/papers.py",
    "workflow/layout_engine/presets.py",
    "workflow/ti2_relayout.py",      # the editor's instrument (on only)
    # declares the i1iO's CHROMIQ_I1IO_* keywords (any CHROMIQ_ keyword);
    # every other chart's .ti2 is byte for byte as before
    "workflow/layout_engine/ti2_writer.py",
    # the i1iO's "what to aim at" paragraph (M-I1IO-AIM-*), rendered from
    # the chart's record; reached only from the i1iO's own Start notices
    "workflow/measurement_messages.py",
    # the i1iSis charts in pieces share the i1iO's `Plan` and compose their
    # sheets through `i1io.sheets` (its ``record`` keyword); reached only for
    # an i1iSis chart with that Beta on, nothing of the i1iO's is changed
    "workflow/isis/pieces.py",
    # ...and their printed sheets: `workflow.isis.sheets` decides by what the
    # chart is whose record is read (an i1iO chart's stays the i1iO's)
    "workflow/isis/sheets.py",
    # an i1iO chart of several pages (2026-11-16): Build Profile's refusal
    # while pages are missing reads the switch first; Create Chart's warning
    # counts the run's pages/ folder, which only that import makes (a stat
    # of a folder that does not exist for any other run)
    "ui/tabs/tab_profile.py",
    "workflow/chart_integrity.py",
    # the i1iO table drive (build step 9, 2026-11-17): the Measure tab's table
    # window, built only by START on an i1iO 2 chart with the Beta on
    "ui/i1io_table_window.py",
    # Only these strips (2026-11-29, wish A): the Measure tab's row, built only when a table
    # chart is loaded with the Beta on; workflow.i1io imported inside its methods only
    "ui/i1io_only_strips.py",
    # Aim at (2026-11-29, the table owner on issue 129): the Measure tab's combo box, built only
    # when a table chart is loaded with the Beta on; workflow.i1io imported inside its methods
    "ui/i1io_aim_at.py",
    # item 80d (hexagonal patches, 29 Nov 2026): an i1iO chart's honeycomb is its own field
    # (`i1io_hex`) and its own side file record; read only for an "IO2" recipe or an existing
    # `.i1io.json` beside a chart, so no other chart is answered differently
    "workflow/hex_support.py",
    # the i1iO redesign (2026-12-01): the one place for its frames. It imports
    # nothing of workflow.i1io; it names the `.ti2` keyword of a landscape
    # chart and the recipe's two markers, read only for an "IO2" recipe or a
    # `.ti2` that carries the keyword (no chart of today does)
    "workflow/layout_engine/page_frame.py",
    # ...and the print routes' upright page (decision B1): a page is replaced
    # only when its own `.ti2` carries that keyword; every other page is
    # handed on as it is and nothing is written
    "workflow/print_frame.py",
    # the warnings' frame (the redesign, step 6): it names A's furniture hook
    # (`workflow.i1io.left_layout.furniture_of`) in words only; it is asked only
    # for a chart whose recipe says "Strip label position" Left, the i1iO's
    "workflow/warning_frame.py",
    # 2026-12-02 (Knut: the help cards carry the table's steps): the help
    # cards' Beta notes. Each i1iO note is asked for only while i1io_enabled()
    # answers True and is left out otherwise, so with the Beta off no card
    # shows a word of it (tests/test_help_cards_beta_notes_follow_their_
    # switch.py); nothing there opens or reads a chart's side file.
    "ui/help_beta_notes.py",
    # 2026-12-29: no reading-time bars on the table. Asked only while i1io_enabled() answers
    # True: off, such a chart is read by hand and keeps its bars
    "workflow/hand_strips.py",
}


def test_the_files_that_name_the_i1io_are_the_known_ones():
    # The hook's own names, not the word: "i1iO" itself appears all over the
    # i1Profiler hand-off code (its device list), which is no hook.
    pat = re.compile(r"workflow\.i1io|\"IO2\"|\.i1io\.json|i1io_enabled|"
                     r"is_i1io_|i1io_support|_i1io_|CHROMIQ_I1IO")
    found = set()
    for base in ("core", "ui", "workflow", "data"):
        for p in (ROOT / base).rglob("*.py"):
            rel = p.relative_to(ROOT).as_posix()
            if rel.startswith(I1IO_OWN):
                continue
            if pat.search(p.read_text(encoding="utf-8", errors="ignore")):
                found.add(rel)
    if pat.search((ROOT / "main.py").read_text(encoding="utf-8")):
        found.add("main.py")
    assert found == HOOKED_FILES, (
        f"new: {sorted(found - HOOKED_FILES)}; gone: "
        f"{sorted(HOOKED_FILES - found)}")
