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
    # re-review R4: bytes, not characters, is said; R2: an engine that is on but absent
    assert "count as two or more" in M.M_CHART_NAME_TOO_LONG.body
    assert "not available on this system" in M.M_CHART_NAMES_SPACED_HAND.body
    for msg in (M.M_CHART_NAME_TOO_LONG, M.M_CHART_NAMES_SPACED_HAND):
        assert msg.approved is False
        assert "has not started a measurement" in msg.body and "—" not in msg.body
    assert "{limit}" in M.M_CHART_NAME_TOO_LONG.body


# ---- re-review R1: when the engine stops on a spaced chart, stock chartread is never tried ----
class _RecordingRunner:
    def __init__(self) -> None:
        self.runs: list[dict] = []

    def run(self, tool, args, cwd, on_line=None, on_finish=None, use_pty=False) -> None:
        self.runs.append({"tool": str(tool), "args": list(args), "on_finish": on_finish})

    def write_stdin(self, text: str) -> None:
        pass

    def abort(self) -> None:
        pass


@pytest.fixture
def _qapp():
    import sys
    from PyQt6.QtCore import QCoreApplication
    yield QCoreApplication.instance() or QCoreApplication(sys.argv)


def _engine_run(tmp_path, spaced_name=""):
    from pathlib import Path
    from workflow.measure_manager import MeasureManager, MeasureParams
    runner = _RecordingRunner()
    mgr = MeasureManager(runner)
    mgr._guided_state = "disabled"
    ti1 = tmp_path / "chart.ti1"
    ti1.write_text("", encoding="utf-8")
    params = MeasureParams(ti1_path=ti1, engine_helper=Path("/fake/chromiq-chartread"),
                           stock_cannot_follow_names=spaced_name)
    lines: list[str] = []
    finished: list[int] = []
    got = {"spaced": [], "fell": [], "resumed": []}
    mgr.spaced_names_read_ended.connect(lambda n, r: got["spaced"].append((n, r)))
    mgr.engine_fell_back.connect(got["fell"].append)
    mgr.engine_fell_back_resumed.connect(got["resumed"].append)
    mgr.start(params, lines.append, finished.append)
    assert len(runner.runs) == 1
    return mgr, runner, lines, finished, got


def _measured_so_far(tmp_path):
    ti3 = tmp_path / "chart.ti3"
    ti3.write_text(
        "CTI3\n\nNUMBER_OF_FIELDS 5\nBEGIN_DATA_FORMAT\n"
        "SAMPLE_ID SAMPLE_LOC XYZ_X XYZ_Y XYZ_Z\nEND_DATA_FORMAT\n\n"
        'NUMBER_OF_SETS 2\nBEGIN_DATA\n1 "0 1" 10 10 10\n2 "0 2" 20 20 20\nEND_DATA\n',
        encoding="utf-8")
    return ti3, ti3.read_bytes()


def _feed(mgr, lines, event):
    import json
    mgr._handle_engine_line(json.dumps(event), lines.append)


def test_a_spaced_chart_never_resumes_on_stock_and_keeps_its_readings(tmp_path, _qapp):
    """Patches read, then the instrument connection drops: no -r resume on stock chartread,
    the ending says why, and the readings on disk are exactly as the engine left them."""
    mgr, runner, lines, finished, got = _engine_run(tmp_path, "0 1")
    ti3, before = _measured_so_far(tmp_path)
    _feed(mgr, lines, {"event": "patch_read", "patch": "0 2", "de": 0.3})
    _feed(mgr, lines, {"event": "strip_read", "strip": "0", "worst_de": 0.4})
    _feed(mgr, lines, {"event": "error", "kind": "coms"})
    runner.runs[-1]["on_finish"](1)
    assert len(runner.runs) == 1, "stock chartread must not be launched"
    assert finished == [1]
    assert got["resumed"] == [] and got["fell"] == []
    assert got["spaced"] and got["spaced"][0][0] == "0 1"
    assert not any("carry on measuring" in ln for ln in lines)
    assert ti3.read_bytes() == before


def test_a_spaced_chart_never_restarts_on_stock(tmp_path, _qapp):
    mgr, runner, lines, finished, got = _engine_run(tmp_path, "0 1")
    _feed(mgr, lines, {"event": "error", "kind": "coms"})
    runner.runs[-1]["on_finish"](1)
    assert len(runner.runs) == 1 and finished == [1] and got["fell"] == []
    assert len(got["spaced"]) == 1


def test_a_spaced_chart_never_takes_the_whole_sheet_fallback(tmp_path, _qapp):
    mgr, runner, lines, finished, got = _engine_run(tmp_path, "0 1")
    mgr._engine_mode_fallback = True
    runner.runs[-1]["on_finish"](0)
    assert len(runner.runs) == 1 and len(got["spaced"]) == 1


def test_a_helper_that_never_started_is_not_rescued_by_stock_on_a_spaced_chart(tmp_path, _qapp):
    mgr, runner, lines, finished, got = _engine_run(tmp_path, "0 1")
    runner.runs[-1]["on_finish"](126)
    assert len(runner.runs) == 1 and finished == [126]


def test_the_user_stopping_a_spaced_chart_is_an_ordinary_ending(tmp_path, _qapp):
    mgr, runner, lines, finished, got = _engine_run(tmp_path, "0 1")
    mgr._user_quit = True
    runner.runs[-1]["on_finish"](1)
    assert len(runner.runs) == 1 and got["spaced"] == []


# ---- …and a chart without spaces keeps every fallback exactly as before ----
def test_an_unspaced_chart_still_restarts_on_stock(tmp_path, _qapp):
    mgr, runner, lines, finished, got = _engine_run(tmp_path)
    _feed(mgr, lines, {"event": "error", "kind": "coms"})
    runner.runs[-1]["on_finish"](1)
    assert len(runner.runs) == 2 and runner.runs[1]["tool"] == "chartread"
    assert got["fell"] and got["spaced"] == []


def test_an_unspaced_chart_still_resumes_on_stock(tmp_path, _qapp):
    mgr, runner, lines, finished, got = _engine_run(tmp_path)
    _measured_so_far(tmp_path)
    _feed(mgr, lines, {"event": "strip_read", "strip": "A", "worst_de": 0.4})
    _feed(mgr, lines, {"event": "error", "kind": "coms"})
    runner.runs[-1]["on_finish"](1)
    assert len(runner.runs) == 2 and "-r" in runner.runs[1]["args"]
    assert got["resumed"] and got["spaced"] == []


def test_an_unspaced_chart_still_takes_the_whole_sheet_fallback(tmp_path, _qapp):
    mgr, runner, lines, finished, got = _engine_run(tmp_path)
    mgr._engine_mode_fallback = True
    runner.runs[-1]["on_finish"](0)
    assert len(runner.runs) == 2 and runner.runs[1]["tool"] == "chartread"


def test_the_tab_tells_the_manager_which_charts_have_spaced_names():
    from ui.tabs.tab_measure import TabMeasure
    src = inspect.getsource(TabMeasure._apply_engine_params)
    assert "p.stock_cannot_follow_names" in src and "location_name_facts" in src
    assert src.index("chartread_engine.helper_path()") < src.index("p.stock_cannot_follow_names")


def test_the_ending_text_is_proposed_says_why_and_keeps_the_readings():
    msg = M.M_CHART_NAMES_SPACED_ENDED
    assert msg.approved is False and "—" not in msg.body
    title, body = msg.render(name="0 22", reason="communication problem")
    assert "“0 22”" in body and "communication problem" in body
    assert "Nothing you have already measured is lost" in body
    assert "(-r)" in body and "without a space" in body
