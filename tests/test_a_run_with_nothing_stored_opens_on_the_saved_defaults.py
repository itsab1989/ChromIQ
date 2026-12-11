"""§4 S4/S5/S8 and the test plan's D1: a target with nothing stored opens on
*"saved defaults, else factory"*, settled by Knut (beta.157, §9 item 4).

Through 4.3.101 the parameter rows of such a target went back to their
parameters.yaml values while the layout panel went to the saved defaults.
Driven on screen on 2026-12-11 (~/Desktop/ChromIQ-work/
2026-12-11_new_target_defaults): Save as Defaults with 777 patches, ColorMunki,
Letter, "Preserve Patch Order" on and Thorough Optimisation off; a run 2 with an
empty meta.json then showed ColorMunki and Letter (the panel's) beside 0
patches, Thorough on and the order randomised (the factory's).

MUTATION: put `w.reset_to_default()` back in place of
`self._reset_row_to_saved_default(...)` in `_open_this_target_on_its_defaults`
(or in the B8-732 missing-row reset of `load_target_settings`) and the matching
test below is red.
"""
from __future__ import annotations

import types

import pytest

from core.argyll_runner import ArgyllRunner
from core.file_manager import FileManager
from core.settings import AppSettings
from ui.tabs.tab_chart import TabChart

SAVED = {("targen", "-f"): 777, ("targen", "-G"): False,
         ("printtarg", "-r"): True, ("printtarg", "-p"): "Letter"}
PREVIOUS_RUN = {("targen", "-f"): 333, ("targen", "-G"): True,
                ("printtarg", "-r"): False, ("printtarg", "-p"): "A4"}


@pytest.fixture
def tab(qapp, tmp_path):
    # ITS OWN STORE: "Save as Defaults" below must not reach the worker's
    # shared sandbox, or every later test in the worker opens on 777 patches.
    from PyQt6.QtCore import QSettings
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "chromiq_test.ini"),
                      QSettings.Format.IniFormat)
    s.set("custom_output_path", str(tmp_path))
    t = TabChart(ArgyllRunner(s), FileManager(s), s)
    t._refresh_manual_command_preview()
    return t


def _row(tab, tool, flag):
    return next(w for w in tab._manual_widgets[tool] if w.flag == flag)


def _set(tab, values):
    for (tool, flag), v in values.items():
        _row(tab, tool, flag).set_value(v)


def _shown(tab):
    return {k: _row(tab, *k).get_raw_value() for k in SAVED}


def _factory(tab):
    return {k: _row(tab, *k)._param.get("default") for k in SAVED}


def _save_defaults(tab):
    # Auto patch count OFF, as on screen: with it on, -f follows the patch
    # count Auto works out and a typed 777 is not what is saved.
    if tab._manual_auto_patches_check is not None:
        tab._manual_auto_patches_check.setChecked(False)
    _set(tab, SAVED)
    assert _shown(tab) == SAVED, "the premise failed: the rows did not take"
    tab._on_save_defaults()


def test_an_empty_store_opens_on_the_saved_defaults(tab):
    _save_defaults(tab)
    _set(tab, PREVIOUS_RUN)                  # what the run before left there
    assert _shown(tab) == PREVIOUS_RUN, "the premise failed"
    tab._open_this_target_on_its_defaults()
    assert _shown(tab) == SAVED, (
        "a target with nothing stored did not open on the saved defaults "
        f"(§4 S4): {_shown(tab)} instead of {SAVED}")


def test_without_saved_defaults_it_is_still_the_factory(tab):
    _set(tab, PREVIOUS_RUN)
    tab._open_this_target_on_its_defaults()
    assert _shown(tab) == _factory(tab)


def test_a_row_the_stored_block_lacks_opens_on_its_saved_default(
        tab, monkeypatch):
    """B8-732's per-row reset follows the same rule: saved, else factory."""
    from workflow.per_target_settings import params_for, snapshot
    _save_defaults(tab)
    p = next(x for x in params_for(tab)
             if x.tool == "targen" and x.flag == "-f")
    blob = snapshot(tab)
    blob.pop(p.key)                          # a block written before "-f" existed
    _row(tab, "targen", "-f").set_value(333)  # the outgoing target's value
    meta = types.SimpleNamespace(create_chart_settings=blob, create_chart_ui={})
    store = types.SimpleNamespace(load_meta=lambda: meta)
    monkeypatch.setattr(tab, "_target_settings_store", lambda: store)
    tab.load_target_settings()
    assert _row(tab, "targen", "-f").get_raw_value() == 777


def test_an_expert_enable_box_comes_back_only_when_it_was_saved(tab):
    """An expert row's tick is part of what was saved: ticked if saved
    ticked, unticked (the factory state) when nothing was saved for it."""
    w = _row(tab, "targen", "-l")            # Total Ink Limit, expert
    if not w.has_separate_enable:
        pytest.skip("the ink limit row has no separate enable box here")
    w.set_value(250)
    w.set_user_enabled(True)
    tab._on_save_defaults()
    w.set_value(300)
    w.set_user_enabled(False)
    tab._open_this_target_on_its_defaults()
    assert w.get_raw_value() == 250 and w.is_enabled_by_user
