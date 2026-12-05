"""4.3.94 (crismi2 #129; review S1 and S3): patch names a reader cannot follow are refused
before any reader starts, with their own words (M-CHART-NAME-TOO-LONG, M-CHART-NAMES-SPACED-HAND).

* ChromIQ's chart-reading engine (which also reads for the i1iO table) keeps a name it goes to
  in 16 bytes: a name of 16 or more could land on another patch. Refused on the table always,
  by hand when the engine reads. ArgyllCMS chartread has no such limit.
* A name with a space, by hand: only patch by patch with the engine (strip labels end in a space
  the hand path does not keep). The table reads such charts as they are.
* Charts with ordinary names pass and nothing is shown.
"""
from __future__ import annotations

import inspect
from types import SimpleNamespace

import pytest

from workflow import measurement_messages as M
from workflow.layout_engine.alphix import (ENGINE_NAME_MAX_BYTES, NameFacts,
                                           location_name_facts)


def _chart(path, names):
    rows = "\n".join(f'{i} "{n}" 10.0 20.0 30.0 1.0 2.0 3.0' for i, n in enumerate(names, 1))
    path.write_text(
        'CTI2\n\nORIGINATOR "test"\nCOLOR_REP "RGB"\n\nNUMBER_OF_FIELDS 8\nBEGIN_DATA_FORMAT\n'
        "SAMPLE_ID SAMPLE_LOC RGB_R RGB_G RGB_B XYZ_X XYZ_Y XYZ_Z\nEND_DATA_FORMAT\n\n"
        f"NUMBER_OF_SETS {len(names)}\nBEGIN_DATA\n{rows}\nEND_DATA\n", encoding="ascii")
    return path


DEFAULT = ["A1", "A2", "B1"]
SPACED = ["0 1", "0 2", "0 22"]
LONG = ["A1", "LONGNAME XYZ A10", "A3"]          # 16 bytes


def test_the_facts_of_a_chart(tmp_path):
    assert location_name_facts(_chart(tmp_path / "d.ti2", DEFAULT)) == NameFacts()
    assert location_name_facts(_chart(tmp_path / "s.ti2", SPACED)) == NameFacts(spaced="0 1")
    f = location_name_facts(_chart(tmp_path / "l.ti2", LONG))
    assert f.too_long == "LONGNAME XYZ A10" and f.spaced == "LONGNAME XYZ A10"
    assert location_name_facts(_chart(tmp_path / "k.ti2", ["LONGNAME XYZ A9"])).too_long == ""
    assert ENGINE_NAME_MAX_BYTES == 15
    assert location_name_facts(tmp_path / "missing.ti2") == NameFacts()


class _Tab:
    """Just what the guard reads of the Measure tab."""
    def __init__(self, engine, pbp):
        self._engine, self._pbp = engine, pbp
        self.shown = []
        self._ti1_path = None
        self._log = SimpleNamespace(appendPlainText=lambda s: None,
                                    ensureCursorVisible=lambda: None)

    def _engine_selected(self):
        return self._engine

    def _is_pbp_checked(self):
        return self._pbp

    def _say_on_screen(self, title, body):
        self.shown.append((title, body))


def _guard(monkeypatch, chart, *, engine, pbp, table=False):
    from ui.tabs.tab_measure import TabMeasure
    from workflow import chartread_engine
    monkeypatch.setattr(chartread_engine, "is_available", lambda *a, **k: True)
    tab = _Tab(engine, pbp)
    blocked = TabMeasure._blocked_by_patch_names(tab, chart, table=table)
    assert blocked == bool(tab.shown)
    return tab.shown[0][0] if tab.shown else None


TOO_LONG = M.M_CHART_NAME_TOO_LONG.render(name="x", limit=15)[0]
SPACED_HAND = M.M_CHART_NAMES_SPACED_HAND.render(name="x")[0]


@pytest.mark.parametrize("engine", [False, True])
@pytest.mark.parametrize("pbp", [False, True])
@pytest.mark.parametrize("table", [False, True])
def test_ordinary_names_pass_every_reader(tmp_path, monkeypatch, engine, pbp, table):
    assert _guard(monkeypatch, _chart(tmp_path / "d.ti2", DEFAULT), engine=engine, pbp=pbp,
                  table=table) is None


@pytest.mark.parametrize("engine,pbp,table,want", [
    (True, True, False, None),             # by hand, patch by patch, the engine: measured
    (True, False, False, SPACED_HAND),     # by hand, strip by strip
    (False, True, False, SPACED_HAND),     # by hand, ArgyllCMS chartread
    (False, False, False, SPACED_HAND),
    (False, False, True, None),            # the i1iO table reads them as they are
])
def test_spaced_names(tmp_path, monkeypatch, engine, pbp, table, want):
    assert _guard(monkeypatch, _chart(tmp_path / "s.ti2", SPACED), engine=engine, pbp=pbp,
                  table=table) == want


@pytest.mark.parametrize("engine,pbp,table,want", [
    (False, False, True, TOO_LONG),        # the table always reads through the engine
    (True, True, False, TOO_LONG),         # by hand with the engine
    (True, False, False, TOO_LONG),
    (False, True, False, SPACED_HAND),     # ArgyllCMS chartread: no limit, but the space
])
def test_a_name_too_long_for_the_engine(tmp_path, monkeypatch, engine, pbp, table, want):
    assert _guard(monkeypatch, _chart(tmp_path / "l.ti2", LONG), engine=engine, pbp=pbp,
                  table=table) == want


def test_an_unspaced_long_name_passes_chartread_and_not_the_engine(tmp_path, monkeypatch):
    chart = _chart(tmp_path / "u.ti2", ["A1", "ABCDEFGHIJKLMNOP1"])
    assert _guard(monkeypatch, chart, engine=False, pbp=False) is None
    assert _guard(monkeypatch, chart, engine=True, pbp=True) == TOO_LONG


def test_the_engine_selected_but_absent_is_chartread(tmp_path, monkeypatch):
    from ui.tabs.tab_measure import TabMeasure
    from workflow import chartread_engine
    monkeypatch.setattr(chartread_engine, "is_available", lambda *a, **k: False)
    tab = _Tab(True, True)
    assert TabMeasure._blocked_by_patch_names(tab, _chart(tmp_path / "s.ti2", SPACED)) is True
    assert tab.shown[0][0] == SPACED_HAND


def test_both_starts_ask_before_any_reader():
    """The hand Start right after the location check; the table's START before its window."""
    from ui.tabs.tab_measure import TabMeasure
    hand = inspect.getsource(TabMeasure._on_start)
    a = hand.index("self._blocked_by_unreadable_locations()")
    b = hand.index("self._blocked_by_patch_names()")
    assert a < b
    table = inspect.getsource(TabMeasure._started_the_table_drive)
    assert table.index("self._blocked_by_patch_names(chart, table=True)") \
        < table.index("TableMeasureWindow")


def test_the_two_texts_are_proposed_and_say_nothing_was_started():
    for msg in (M.M_CHART_NAME_TOO_LONG, M.M_CHART_NAMES_SPACED_HAND):
        assert msg.approved is False
        assert "has not started a measurement" in msg.body and "—" not in msg.body
    assert "{limit}" in M.M_CHART_NAME_TOO_LONG.body
