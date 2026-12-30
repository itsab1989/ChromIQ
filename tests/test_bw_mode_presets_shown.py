"""The black and white presets in "Settings for built-in presets" (the gear).

They are built-in presets like all others, so they can be hidden like all
others (Basti, 2026-12-29): one by one or the whole group, for good, also
across switching a Beta off and on, and without touching any other group.
"Hidden" is what it is for every group: under the group's arrow row.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QSettings, Qt                    # noqa: E402
from PyQt6.QtWidgets import QDialog                       # noqa: E402

import core.curated_presets as cp                         # noqa: E402
import ui.tabs.tab_chart as T                             # noqa: E402
from tests.test_k41_preset_paper_filter import (          # noqa: E402
    _listed, _listed_keys, _open_all_arrows, choose_manual_paper)
from ui.dialogs import builtin_presets_shown_dialog as D  # noqa: E402
from workflow.bw_mode import support                      # noqa: E402
from workflow.fd9 import support as fd9                   # noqa: E402
from workflow.i1io import support as i1io                 # noqa: E402

BW = {p.key for p in T.BW_PRESETS}
OWN_BETA = {p.key: p.instrument for p in T.BW_PRESETS
            if p.instrument in ("IO2", "FD9")}
PLAIN = sorted(BW - set(OWN_BETA))


@pytest.fixture(autouse=True)
def betas():
    mods = (support, fd9, i1io)
    before = [m._latched for m in mods]

    def switch(bw=True, table=False, reader=False):
        for m, on in zip(mods, (bw, reader, table)):
            m.set_enabled_for_this_process(on)
    switch()
    yield switch
    for m, b in zip(mods, before):
        m._latched = b


@pytest.fixture
def started(qapp, tmp_path):
    """A function: "start ChromIQ (again)" with the same settings file."""
    from core.argyll_runner import ArgyllRunner
    from core.file_manager import FileManager
    from core.settings import AppSettings
    tabs = []

    def start():
        s = AppSettings()
        s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
        s.set("custom_output_path", str(tmp_path / "out"))
        t = T.TabChart(ArgyllRunner(s), FileManager(s), s)
        tabs.append(t)
        return t
    yield start
    for t in tabs:
        t.hide()
        t.deleteLater()


def _window(tab, monkeypatch, act=None, ok=True) -> dict:
    """Open the gear window, do *act* with ``{heading: {key: row}}``, press OK
    (or Close); returns what it showed: ``{heading: {key: ticked}}``."""
    seen: dict = {}

    def run(dlg):
        rows = {g.text(0): {g.child(i).data(0, D._KEY_ROLE): g.child(i)
                            for i in range(g.childCount())}
                for g in dlg._groups}
        for h, e in rows.items():
            seen[h] = {k: c.checkState(0) == Qt.CheckState.Checked
                       for k, c in e.items()}
        if act:
            act(rows, {g.text(0): g for g in dlg._groups})
        return (QDialog.DialogCode.Accepted if ok
                else QDialog.DialogCode.Rejected)
    monkeypatch.setattr(D.BuiltinPresetsShownDialog, "exec", run)
    tab._open_builtin_presets_shown()
    return seen


def _in_list(tab) -> set:
    """The black and white presets in the closed Presets list."""
    return _listed_keys(tab) & BW


def _others(seen: dict) -> dict:
    return {h: e for h, e in seen.items() if h != T._BW_GROUP}


def _every_paper(tab) -> None:
    tab._settings.set(cp.PAPER_FILTER_KEY, False)
    tab._populate_preset_combo({})


def test_the_group_is_there_with_every_entry_like_the_others(
        started, betas, monkeypatch):
    betas(table=True, reader=True)
    seen = _window(started(), monkeypatch)
    assert set(seen[T._BW_GROUP]) == BW
    assert all(seen[T._BW_GROUP].values()), "shown by default"
    betas(bw=False, table=True, reader=True)
    assert T._BW_GROUP not in _window(started(), monkeypatch)


def test_one_hidden_and_the_whole_group_hidden(started, monkeypatch):
    tab = started()
    _every_paper(tab)
    assert _in_list(tab) == set(PLAIN)
    before = _window(tab, monkeypatch)

    def one(rows, _groups):
        rows[T._BW_GROUP][PLAIN[0]].setCheckState(0, Qt.CheckState.Unchecked)
    _window(tab, monkeypatch, one, ok=False)
    assert _in_list(tab) == set(PLAIN), "Close stores nothing"
    _window(tab, monkeypatch, one)
    assert _in_list(tab) == set(PLAIN[1:])
    _open_all_arrows(tab)
    assert _in_list(tab) == set(PLAIN), "the arrow row still has it"

    def all_of_it(_rows, groups):
        groups[T._BW_GROUP].setCheckState(0, Qt.CheckState.Unchecked)
    again = started()
    _window(again, monkeypatch, all_of_it)
    assert not _in_list(again)
    after = _window(again, monkeypatch)
    assert not any(after[T._BW_GROUP].values())
    assert _others(after) == _others(before), "another group changed"


def test_the_choice_survives_a_restart_and_the_betas_going_off_and_on(
        started, betas, monkeypatch):
    betas(table=True, reader=True)
    table = next(k for k, v in OWN_BETA.items() if v == "IO2")
    gone = {PLAIN[0], table}
    tab = started()

    def hide(rows, _groups):
        for k in gone:
            rows[T._BW_GROUP][k].setCheckState(0, Qt.CheckState.Unchecked)
    before = _window(tab, monkeypatch, hide)

    def left():
        s = _window(started(), monkeypatch)
        return {k for k, on in s[T._BW_GROUP].items() if not on}
    assert left() == gone
    # OK pressed while a Beta is off must not touch what is not listed then
    betas(bw=False)
    assert T._BW_GROUP not in _window(started(), monkeypatch, lambda *a: None)
    betas(bw=True)
    assert left() == {PLAIN[0]}, "the table's entry is not listed now"
    _window(started(), monkeypatch, lambda *a: None)
    betas(table=True, reader=True)
    assert left() == gone
    assert _others(_window(started(), monkeypatch)) == _others(before)


@pytest.mark.parametrize("table,reader", [(False, False), (True, False),
                                          (False, True)])
def test_the_table_and_the_fd9_follow_their_own_beta(
        started, betas, monkeypatch, table, reader):
    betas(table=table, reader=reader)
    want = set(PLAIN) | {k for k, v in OWN_BETA.items()
                         if (table if v == "IO2" else reader)}
    tab = started()
    _every_paper(tab)
    assert set(_window(tab, monkeypatch)[T._BW_GROUP]) == want
    assert _in_list(tab) == want


@pytest.mark.parametrize("paper", ["A4", "Letter", "420x297"])
def test_the_paper_filter_works_for_them(started, paper):
    tab = started()
    tab._settings.set(cp.PAPER_FILTER_KEY, True)
    choose_manual_paper(tab, paper)
    want = {k for k in PLAIN if T.builtin_preset_paper(k) == paper}
    assert bool(want) == (paper != "420x297")
    _open_all_arrows(tab)
    assert _in_list(tab) == want
    assert (T._BW_GROUP in [t for t, _d in _listed(tab)]) == bool(want)
