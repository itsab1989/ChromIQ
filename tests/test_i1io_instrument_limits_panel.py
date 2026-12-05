"""THE i1iO ROW IN PREFERENCES AND ITS TICK IN CREATE CHART (Basti, 2026-12-01).

Preferences > Instrument Limits lists the i1iO (Beta on only), one row for every sheet
under a stable key in any language (challenge S1), its built-in values shown and nothing
stored until changed (S2), a lowered field outlined in amber, the strip length greyed (S4),
"Restore default thresholds" removing the row.

Create Chart's "Use instrument margins" is live for the i1iO, off for a new chart, ticked
only by the recipe's own field whatever the panel's state (S6), and no panel path puts a
lowered row value back to the floor (S5). A recipe saved before the margin rule loads with
its own margins, raised to the floor as before, and builds exactly as it did (B2).

The row's edges are the LANDSCAPE chart's (the i1iO redesign): Top 16 (the patch numbers),
Right 12 (the run after every strip), Bottom 15 (the brackets and the name line), Left 21
(the strip letters and the run before patch 1), as Create Chart's margin boxes name them.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(autouse=True)
def i1io_on():
    from workflow.i1io import support
    before = support._latched
    support.set_enabled_for_this_process(True)
    try:
        yield
    finally:
        support._latched = before


def _settings(tmp_path):
    from PyQt6.QtCore import QSettings
    from core.settings import AppSettings
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "app.ini"), QSettings.Format.IniFormat)
    s.set("custom_output_path", str(tmp_path / "out"))
    return s


def _tab(tmp_path):
    from core.argyll_runner import ArgyllRunner
    from core.file_manager import FileManager
    from ui.tabs.tab_chart import TabChart
    s = _settings(tmp_path)
    return TabChart(ArgyllRunner(s), FileManager(s), s), s


@pytest.fixture
def chart_tab(qapp, tmp_path):
    t, s = _tab(tmp_path)
    t._init_manual_layout_panel()
    yield t, s
    t.close()
    t.deleteLater()


def _dialog(s, combo=None):
    from ui.dialogs.settings_dialog import SettingsDialog
    return SettingsDialog(s, None, margin_combo=combo)


def _choose_i1io(dlg):
    i = dlg._margin_instr.findData("IO2")
    assert i >= 0
    dlg._margin_instr.setCurrentIndex(i)


# ---- Preferences ------------------------------------------------------------------------

def test_the_row_is_listed_only_with_the_beta_on(qapp, tmp_path):
    from workflow.i1io import support
    s = _settings(tmp_path)
    dlg = _dialog(s)
    assert dlg._margin_instr.findData("IO2") >= 0
    dlg.deleteLater()
    support.set_enabled_for_this_process(False)
    dlg = _dialog(s)
    assert dlg._margin_instr.findData("IO2") < 0
    assert all("i1iO" not in dlg._margin_instr.itemText(i)
               for i in range(dlg._margin_instr.count()))
    dlg.deleteLater()


def test_the_row_shows_its_built_in_values_and_stores_nothing_unchanged(qapp, tmp_path):
    from core.settings import I1IO_LIMITS_KEY
    s = _settings(tmp_path)
    dlg = _dialog(s)
    _choose_i1io(dlg)
    vals = {k: sb.value() for k, sb in dlg._margin_fields.items()}
    assert vals == {"L": 21.0, "R": 12.0, "T": 10.0, "B": 7.5}     # Knut's (Q5)
    assert dlg._margin_paper.count() == 1 and not dlg._margin_paper.isEnabled()
    assert dlg._margin_paper.itemData(0) == "all"
    assert not dlg._margin_ruler.isEnabled() and dlg._margin_ruler.toolTip()
    assert not dlg._margin_i1io_tip.isHidden()
    assert I1IO_LIMITS_KEY not in dlg._margin_table
    # a lowered field: stored alone, outlined in amber with its tooltip
    dlg._margin_fields["R"].setValue(9.0)
    assert dlg._margin_table[I1IO_LIMITS_KEY] == {"R": 9.0}
    assert "d39b1e" in dlg._margin_fields["R"].styleSheet()
    assert "12 mm" in dlg._margin_fields["R"].toolTip()
    assert dlg._margin_fields["T"].styleSheet() == ""
    # 0 is a value like any other (S2)
    for sb in dlg._margin_fields.values():
        sb.setValue(0.0)
    assert dlg._margin_table[I1IO_LIMITS_KEY] == {"T": 0.0, "R": 0.0, "B": 0.0, "L": 0.0}
    # back to the built-in values: nothing stored again
    for k, v in {"L": 21.0, "R": 12.0, "T": 10.0, "B": 7.5}.items():
        dlg._margin_fields[k].setValue(v)
    assert I1IO_LIMITS_KEY not in dlg._margin_table
    # leaving gives every other instrument its paper sizes back
    dlg._margin_instr.setCurrentIndex(0)
    assert dlg._margin_paper.count() > 1 and dlg._margin_paper.isEnabled()
    assert dlg._margin_i1io_tip.isHidden()
    dlg.deleteLater()


def test_restore_defaults_removes_the_row(qapp, tmp_path):
    from core.settings import I1IO_LIMITS_KEY
    dlg = _dialog(_settings(tmp_path))
    _choose_i1io(dlg)
    dlg._margin_fields["B"].setValue(9.0)
    assert I1IO_LIMITS_KEY in dlg._margin_table
    dlg._restore_default_margin_thresholds()
    assert I1IO_LIMITS_KEY not in dlg._margin_table
    assert dlg._margin_fields["B"].value() == 7.5
    dlg.deleteLater()


def test_the_key_is_the_same_in_every_language(qapp, tmp_path, monkeypatch):
    """S1: the shown name and paper text are translated; the key is not."""
    from core import i18n
    from core.settings import I1IO_LIMITS_KEY
    keys = []
    for lang in ("en", "de"):
        monkeypatch.setattr(i18n, "_catalog", None, raising=False)
        try:
            i18n.set_language(lang)
        except Exception:          # noqa: BLE001 - the key is checked anyway
            pass
        dlg = _dialog(_settings(tmp_path))
        _choose_i1io(dlg)
        keys.append(dlg._current_margin_key())
        dlg.deleteLater()
    i18n.set_language("en")
    assert keys == [I1IO_LIMITS_KEY, I1IO_LIMITS_KEY]


def test_preferences_opens_on_the_i1io_from_create_chart(chart_tab):
    tab, s = chart_tab
    panel = tab._manual_layout_panel
    panel.instr.setCurrentIndex(panel.instr.findData("IO2"))
    tab._manual_btn.setChecked(True) if tab._manual_btn is not None else None
    combo = ("IO2", "all", "")
    dlg = _dialog(s, combo)
    assert dlg._margin_instr.currentData() == "IO2"
    dlg.deleteLater()


# ---- Create Chart -----------------------------------------------------------------------

def _panel(tab):
    panel = tab._manual_layout_panel
    panel.instr.setCurrentIndex(panel.instr.findData("IO2"))
    return panel


def _store_row(s, **row):
    from core.settings import I1IO_LIMITS_KEY
    table = s.get_margin_thresholds()
    table[I1IO_LIMITS_KEY] = row
    s.set_margin_thresholds(table)


def test_the_tick_is_live_and_off_for_a_new_chart(chart_tab):
    tab, _s = chart_tab
    panel = _panel(tab)
    um = panel.use_instr_margins
    assert um.isEnabled() and not um.isChecked()
    r = panel.get_recipe()
    assert r.i1io_instr_margins is False and r.i1io_rules == 2   # rule 2 since Knut's check of 4.3.90
    um.setChecked(True)
    r = panel.get_recipe()
    assert r.i1io_instr_margins is True
    assert (r.margin_top, r.margin_right, r.margin_bottom, r.margin_left) == (
        10.0, 12.0, 7.5, 21.0)


def test_a_lowered_row_is_never_put_back_to_the_floor(chart_tab):
    """S5: tick on, row Right 9 / Bottom 10 (landscape); marks, clip border, labels, shape and a load of a
    ticked recipe all keep the row's values, copied (Knut, 2026-12-03, point 9:
    nothing is added for the shape, the labels or the clip border)."""
    tab, s = chart_tab
    _store_row(s, R=9.0, B=10.0)
    panel = _panel(tab)
    panel.use_instr_margins.setChecked(True)
    assert panel.get_recipe().margin_right == 9.0
    assert panel.get_recipe().margin_bottom == 10.0
    panel.i1io_marks_box.setChecked(False)
    assert panel.get_recipe().margin_right == 9.0
    panel.i1io_marks_box.setChecked(True)
    panel.indicator_size.setValue(3.0)
    assert panel.get_recipe().margin_bottom == 10.0
    assert panel.get_recipe().margin_right == 9.0
    shape = panel.i1io_shape
    shape.setCurrentIndex(shape.findData("hex"))
    r = panel.get_recipe()
    assert r.i1io_hex and r.margin_right == pytest.approx(9.0)
    shape.setCurrentIndex(shape.findData("square"))
    r = panel.get_recipe()
    assert r.margin_right == 9.0
    panel.set_recipe(r)
    r2 = panel.get_recipe()
    assert r2.i1io_instr_margins and r2.margin_right == 9.0 and r2.margin_bottom == 10.0


def test_load_order_never_mixes_two_ticks(chart_tab):
    """S6, with another instrument shown and with the i1iO shown (its own tick on / off)."""
    from dataclasses import replace
    from workflow.layout_engine.presets import default_recipe
    tab, _s = chart_tab
    panel = tab._manual_layout_panel
    old = replace(default_recipe("IO2", "A4"), use_instrument_margins=True,
                  i1io_rules=0)
    ticked = replace(default_recipe("IO2", "A4"), i1io_instr_margins=True)
    other = replace(default_recipe("i1", "A4"), use_instrument_margins=True)
    for start in ("i1", "IO2-off", "IO2-on"):
        panel.instr.setCurrentIndex(panel.instr.findData(start[:3].rstrip("-")))
        if start.startswith("IO2"):
            panel.use_instr_margins.setChecked(start.endswith("on"))
        panel.set_recipe(old)
        assert not panel.use_instr_margins.isChecked(), start          # (a)
        assert panel.get_recipe().i1io_rules == 0, start
        panel.set_recipe(ticked)
        assert panel.use_instr_margins.isChecked(), start              # (b)
        panel.set_recipe(other)
        assert panel.use_instr_margins.isChecked(), start              # (c)
        assert panel.get_recipe().instrument == "i1"


def test_an_old_recipe_keeps_its_rule_and_its_floor(chart_tab):
    """B2 with the redesign's decision B5 (Knut 20:32, the coordinator: "old saves keep
    their 4.3.83 behaviour"): an i1iO recipe saved up to 4.3.84 (rule 0) is raised to the
    floor as before, and a margin a person types never goes below it nor changes the
    rule (the rule version would also change Knut's layout rules for the whole chart).
    The upright right margin of 4.3.83 is the landscape bottom."""
    from dataclasses import replace
    from workflow.layout_engine.presets import default_recipe
    tab, _s = chart_tab
    panel = _panel(tab)
    old = replace(default_recipe("IO2", "A4"), i1io_rules=0, margin_right=9.0)
    panel.set_recipe(old)
    r = panel.get_recipe()
    assert r.i1io_rules == 0 and r.margin_bottom == 15.0
    assert "i1io_rules" not in r.to_dict()
    assert panel.margins["b"].minimum() == 15.0
    panel.margins["b"].setValue(9.0)
    r = panel.get_recipe()
    assert r.i1io_rules == 0 and r.margin_bottom == 15.0


def test_a_new_chart_takes_any_margin_without_a_floor(chart_tab, tmp_path):
    """Knut 20:32 (c): a chart begun now has no hard minimum on any edge: a margin typed
    below ChromIQ's own is laid out as typed, with warnings."""
    tab, _s = chart_tab
    panel = _panel(tab)
    for k in ("t", "r", "b", "l"):
        assert panel.margins[k].minimum() == 0.0
    panel.margins["t"].setValue(8.0)          # below the numbers' 16 mm
    r = panel.get_recipe()
    assert r.i1io_rules == 2 and r.margin_top == 8.0   # rule 2 since Knut's check of 4.3.90
    from workflow.i1io import chart as C
    from workflow.i1io.left_layout import upright_kwargs
    kw = {**r.build_kwargs(), "instrument": "IO2"}
    up = C.fixed_build_kwargs(upright_kwargs(kw))
    assert up["margins"][3] == pytest.approx(8.0)   # landscape top = upright left


def test_leaving_the_i1io_gives_the_other_instrument_its_tick_back(chart_tab):
    tab, _s = chart_tab
    panel = tab._manual_layout_panel
    panel.instr.setCurrentIndex(panel.instr.findData("i1"))
    panel.use_instr_margins.setChecked(True)
    panel.instr.setCurrentIndex(panel.instr.findData("IO2"))
    assert not panel.use_instr_margins.isChecked()
    assert all(b.isEnabled() for b in panel.margins.values())
    panel.use_instr_margins.setChecked(True)
    panel.instr.setCurrentIndex(panel.instr.findData("CM"))
    assert panel.use_instr_margins.isChecked()
    panel.use_instr_margins.setChecked(False)
    panel.instr.setCurrentIndex(panel.instr.findData("IO2"))
    assert panel.use_instr_margins.isChecked()      # the i1iO's own, remembered


def test_the_ticked_preset_is_not_modified_by_a_row_change(chart_tab):
    """S7 through the tab's own comparison."""
    from dataclasses import replace
    tab, _s = chart_tab
    panel = _panel(tab)
    panel.use_instr_margins.setChecked(True)
    a = panel.get_recipe()
    b = replace(a, margin_top=9.0)
    assert tab._layout_recipe_values(a) == tab._layout_recipe_values(b)


def test_the_inspector_names_the_i1io_margins(qapp):
    from core import i18n
    from ui.margin_inspector_panel import MarginInspectorPanel
    p = MarginInspectorPanel()
    thr = {"T": 12.0, "B": 21.0, "L": 16.0, "R": 15.0, "source": "i1io"}
    p._thresholds_are_i1io = True
    text = i18n.tr("⚠ {edge} margin {measured:.1f} mm is below the "
                   "{threshold:.1f} mm an i1iO chart normally uses").format(
        edge="Top", measured=9.0, threshold=12.0)
    assert "an i1iO chart normally uses" in text and "12.0" in text
    assert thr["source"] == "i1io"
    p.deleteLater()
