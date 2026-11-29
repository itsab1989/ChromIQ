"""i1iSis CHARTS IN PIECES IN CREATE CHART (Guided and Manual, the Beta on).

Guided offers the sheets a model cannot take after the others and counts
sheets and pieces; 11 x 17 in stays chosen when the model changes. Manual
counts with its own i1iSis group's model (never Guided's), says the pieces
only behind the paper's (i), keeps a restored chart's division until the
paper or the model changes, and refuses a stored division that cannot be
built before anything is drawn or moved aside, with a way out.
"""
from __future__ import annotations

import re
from dataclasses import replace

import pytest

from workflow.isis import pieces as P
from workflow.layout_engine import presets


@pytest.fixture(autouse=True)
def isis_on():
    from workflow.isis import support
    was = support.isis_enabled()
    support.set_enabled_for_this_process(True)
    yield
    support.set_enabled_for_this_process(was)


@pytest.fixture
def tab(qtbot, tmp_path):
    from PyQt6.QtCore import QSettings

    from core.argyll_runner import ArgyllRunner
    from core.file_manager import FileManager
    from core.settings import AppSettings
    from ui.tabs import tab_chart
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "i.ini"), QSettings.Format.IniFormat)
    s.set("custom_output_path", str(tmp_path / "projects"))
    s.set("use_chromiq_layout_engine", True)
    t = tab_chart.TabChart(ArgyllRunner(s), FileManager(s), s)
    qtbot.addWidget(t)
    return t


def _guided(tab, paper, model="standard"):
    tab._switch_mode("guided")
    i = tab._instr_combo.findData("XRISIS")
    tab._instr_combo.setCurrentIndex(i)
    tab._instr_combo.activated.emit(i)
    tab._isis_model_combo.setCurrentIndex(
        tab._isis_model_combo.findData(model))
    tab._paper_combo.setCurrentIndex(tab._paper_combo.findData(paper))
    tab._update_patch_count()


def test_guided_offers_the_large_sheets_and_counts_sheets_and_pieces(tab):
    _guided(tab, "A3")
    codes = [tab._paper_combo.itemData(i)
             for i in range(tab._paper_combo.count())]
    assert codes[:5] == ["A4", "Letter", "148x210", "127x178", "203x254"]
    assert "A2" in codes and "250x353" in codes
    shown = re.search(r"(\d+) SHEETS? · (\d+) PIECES?",
                      tab._patch_detail_lbl.text())
    assert shown and int(shown.group(2)) == 2
    assert "pieces of 210 x 297 mm" in tab._paper_tip._live_note
    assert "2016" in tab._patch_count_lbl.text().replace(",", "")
    # the XL model takes A3 as it is: one chart, pages again
    _guided(tab, "A3", "xl")
    assert "PIECE" not in tab._patch_detail_lbl.text()


def test_11x17_stays_chosen_when_the_model_changes(tab):
    _guided(tab, "279x432", "xl")
    tab._isis_model_combo.setCurrentIndex(
        tab._isis_model_combo.findData("standard"))
    assert tab._paper_combo.currentData() == "279x432"
    assert "PIECES" in tab._patch_detail_lbl.text()


def _manual(tab, paper, model=""):
    tab._switch_mode("manual")
    panel = tab._manual_layout_panel
    panel.set_recipe(replace(presets.default_recipe("XRISIS", paper),
                             dpi=72, isis_model=model))
    return panel


def test_manual_counts_with_its_own_model_not_guideds(tab):
    _guided(tab, "A4", "xl")           # Guided says XL
    panel = _manual(tab, "A3", "")      # Manual's group says standard
    assert tab._isis_model_on_screen() == "standard"
    assert tab._recipe_capacity() == 2016
    panel.isis_model.setCurrentIndex(panel.isis_model.findData("xl"))
    assert tab._isis_model_on_screen() == "xl"
    assert tab._recipe_capacity() == 2352
    assert panel._pages_lbl.text() != ""


def test_manual_keeps_a_restored_division_until_the_paper_changes(tab):
    panel = _manual(tab, "A3")
    token = P.token_of(P.rule_plan((297.0, 420.0), "standard"), "standard")
    panel.set_recipe(replace(presets.default_recipe("XRISIS", "A3"),
                             isis_pieces=token, dpi=72))
    assert panel.get_recipe().isis_pieces == token
    panel.margins["t"].setValue(7.0)            # nothing that decides it
    assert panel.get_recipe().isis_pieces == token
    panel.paper.setCurrentIndex(panel.paper.findData("A2"))
    assert panel.get_recipe().isis_pieces == ""


def test_a_stored_division_that_cannot_be_built_is_refused_first(
        tab, monkeypatch):
    from PyQt6.QtWidgets import QMessageBox
    panel = _manual(tab, "A3")
    panel.set_recipe(replace(presets.default_recipe("XRISIS", "A3"),
                             isis_pieces=P.NOT_TRUSTED + ";earlier", dpi=72))
    seen = []

    def run(box):
        seen.append((box.windowTitle(), box.informativeText(),
                     [b.text() for b in box.buttons()]))
        return 0
    monkeypatch.setattr(QMessageBox, "exec", run)
    monkeypatch.setattr(tab, "_mode_name", lambda: "manual")
    assert tab._refuse_isis_record() is True             # cancelled
    title, text, buttons = seen[-1]
    assert "earlier version" in text and "change that" not in text
    assert "Make a new chart on today's layout" in buttons
    # the way out: the panel forgets the division and Generate goes on
    monkeypatch.setattr(QMessageBox, "clickedButton", lambda box: next(
        b for b in box.buttons() if b.text().startswith("Make a new")))
    assert tab._refuse_isis_record() is False
    assert panel.get_recipe().isis_pieces == ""
    assert tab._refuse_isis_record() is False
    # an agreeing division is no reason to ask
    token = P.token_of(P.rule_plan((297.0, 420.0), "standard"), "standard")
    panel.set_recipe(replace(presets.default_recipe("XRISIS", "A3"),
                             isis_pieces=token, dpi=72))
    n = len(seen)
    assert tab._refuse_isis_record() is False and len(seen) == n


def test_the_panel_says_the_pieces_behind_the_papers_i_only(tab):
    panel = _manual(tab, "A3")
    panel.changed.emit()
    note = panel._i1io_pieces_note
    assert not note.isVisible() and "pieces of 210 x 297 mm" in note.text()
    assert panel._pages_lbl.text().startswith("Sheets")
    panel.paper.setCurrentIndex(panel.paper.findData("A4"))
    panel.changed.emit()
    assert panel._pages_lbl.text().startswith("Pages")


class _Archived(Exception):
    pass


@pytest.mark.parametrize("dest", ["into_replace", "into_chart"])
def test_a_patch_set_load_refuses_before_the_run_is_archived(
        tab, tmp_path, monkeypatch, dest):
    """Load patch set into a run with an i1iSis recipe whose division cannot
    be built: the refusal comes BEFORE the run's chart and measurement are
    moved to old/ (the results question and the archive come after it), and
    Cancel loads nothing."""
    from PyQt6.QtWidgets import QMessageBox

    from tests._i1io_baseline import write_ti1
    from ui.tabs import tab_chart as T
    panel = _manual(tab, "A3")
    panel.set_recipe(replace(presets.default_recipe("XRISIS", "A3"),
                             isis_pieces=P.NOT_TRUSTED + ";earlier", dpi=72))
    monkeypatch.setattr(tab, "_mode_name", lambda: "manual")
    ti1 = write_ti1(tmp_path / "set.ti1", 60)
    monkeypatch.setattr(T, "open_file_dialog", lambda *a, **k: str(ti1))
    monkeypatch.setattr(tab, "_ti1_load_destination", lambda src: dest)
    monkeypatch.setattr(tab, "_align_current_run_to_target", lambda: None)
    archived, titles = [], []

    def archive():
        archived.append(True)
        raise _Archived()
    monkeypatch.setattr(tab, "_archive_run_for_replace", archive)
    monkeypatch.setattr(QMessageBox, "exec",
                        lambda box: titles.append(box.windowTitle() or box.text()[:80]) or 0)
    tab._on_load_ti1()
    assert titles and titles[0] == "This chart cannot be drawn again as it is", titles
    assert not archived
    assert tab._preset_ti1_path is None          # nothing was loaded
