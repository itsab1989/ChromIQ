"""4.3.131: stored values that are put on screen are not a user's choice.

printtarg's -K and -I switch each other off. ChromIQ fills the project's .cal
into both rows, and a path that is put into a file row ticks it: loading a run
with -K on therefore ticked -I for a moment, and -K was gone without a word.
The next Generate made the chart without the calibration.

Now only a person's tick switches the other one off, on every path that loads
stored values, and two that are stored as on are both switched off and asked
about at Generate.
"""
from __future__ import annotations

import json
import types

import pytest

from core.argyll_runner import ArgyllRunner
from core.file_manager import FileManager
from core.settings import AppSettings
from ui.tabs import tab_chart as TC
from ui.tabs.tab_chart import TabChart
from workflow.per_target_settings import snapshot


@pytest.fixture
def make(qapp, tmp_path):
    from PyQt6.QtCore import QSettings
    (tmp_path / "a.cal").write_text("CAL\n", encoding="utf-8")

    def new(engine=False):
        s = AppSettings()
        s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
        s.set("custom_output_path", str(tmp_path / "home"))
        s.set("calibration_mode", True)
        s.set("use_chromiq_layout_engine", engine)
        s.set("chart_mode", "manual")
        t = TabChart(ArgyllRunner(s), FileManager(s), s)
        t._switch_mode("manual")
        return t
    return new


def _screen(tab, tmp, k, i):
    """A state of the two rows, not a click: no signal is sent."""
    for pw, on in ((tab._manual_cal_k_pw, k), (tab._manual_cal_i_pw, i)):
        for w in (pw._control, pw._enable_check):
            w.blockSignals(True)
        pw._control.setText(str(tmp / "a.cal"))
        pw._control.setEnabled(on)
        pw._enable_check.setChecked(on)
        for w in (pw._control, pw._enable_check):
            w.blockSignals(False)


def _on(tab):
    return (tab._manual_cal_k_pw.is_enabled_by_user,
            tab._manual_cal_i_pw.is_enabled_by_user)


def _store(blob):
    meta = types.SimpleNamespace(create_chart_settings=blob, create_chart_ui={})
    return types.SimpleNamespace(load_meta=lambda: meta)


def _preset(tab):
    d = {}
    for tool, rows in tab._manual_widgets.items():
        for pw in rows:
            d[f"{tool}_{pw.flag}"] = pw.get_raw_value()
            if pw.has_separate_enable:
                d[f"{tool}_{pw.flag}_enabled"] = pw.is_enabled_by_user
    return d


# Each path stores what is on screen and returns what puts it back.
def _a_run(tab, tmp, mp):
    blob = json.loads(json.dumps(snapshot(tab)))
    mp.setattr(tab, "_target_settings_store", lambda: _store(blob))
    return tab.load_target_settings


def _a_new_run(tab, tmp, mp):
    f = tmp / "seed.json"
    f.write_text(json.dumps(snapshot(tab)), encoding="utf-8")
    mp.setattr(tab, "_target_settings_store", lambda: None)
    mp.setattr(tab, "_new_run_seed_path", lambda: f)
    return tab.load_target_settings


def _a_run_without_settings(tab, tmp, mp):
    tab._on_save_defaults()
    return tab._open_this_target_on_its_defaults


def _a_run_that_lacks_the_rows(tab, tmp, mp):
    tab._on_save_defaults()
    blob = {k: v for k, v in snapshot(tab).items()
            if k not in ("printtarg-K", "printtarg-I")}
    mp.setattr(tab, "_target_settings_store", lambda: _store(blob))
    return tab.load_target_settings


def _a_saved_preset(tab, tmp, mp):
    data = json.loads(json.dumps(_preset(tab)))
    return lambda: tab._restore_user_preset(data)


def _no_preset(tab, tmp, mp):
    tab._on_save_defaults()
    return lambda: tab._on_preset_selected(0)


def _the_start(tab, tmp, mp):
    tab._on_save_defaults()
    return tab._restore_defaults


def _the_charts_record(tab, tmp, mp):
    f = tmp / "c.channels.json"
    f.write_text(json.dumps({
        "printtarg_fields": tab._snapshot_printtarg_fields(),
        "create_chart_settings": snapshot(tab)}), encoding="utf-8")
    return lambda: tab._apply_loaded_chart_settings(f)


def _an_older_charts_record(tab, tmp, mp):
    f = tmp / "c.channels.json"
    f.write_text(json.dumps(
        {"printtarg_fields": tab._snapshot_printtarg_fields()}), encoding="utf-8")
    return lambda: tab._apply_loaded_chart_settings(f)


def _a_refused_preset(tab, tmp, mp):
    snap = tab._snapshot_preset_state()
    assert snap
    return lambda: tab._restore_preset_state(snap)


PATHS = [_a_run, _a_new_run, _a_run_without_settings,
         _a_run_that_lacks_the_rows, _a_saved_preset, _no_preset, _the_start,
         _the_charts_record, _an_older_charts_record, _a_refused_preset]
K, I, NONE, BOTH = (True, False), (False, True), (False, False), (True, True)


@pytest.mark.parametrize("engine", [False, True])
@pytest.mark.parametrize("path", PATHS, ids=lambda f: f.__name__[1:])
def test_what_was_stored_comes_back(make, tmp_path, monkeypatch, path, engine):
    tab = make(engine)
    for stored, before in ((K, I), (K, NONE), (K, K), (I, K), (I, NONE),
                           (NONE, K), (NONE, I)):
        _screen(tab, tmp_path, *stored)
        load = path(tab, tmp_path, monkeypatch)
        _screen(tab, tmp_path, *before)
        load()
        assert _on(tab) == stored, (stored, before)
        args = tab._collect_manual().extra_printtarg_args or ""
        assert ("-K " in args, "-I " in args) == stored
        assert not tab._cal_choice_lost


@pytest.mark.parametrize("path", PATHS, ids=lambda f: f.__name__[1:])
def test_two_that_are_stored_as_on_are_asked_about(make, tmp_path, monkeypatch,
                                                   qapp, path):
    tab = make()
    _screen(tab, tmp_path, *BOTH)
    load = path(tab, tmp_path, monkeypatch)
    _screen(tab, tmp_path, *NONE)
    load()
    assert _on(tab) == NONE
    for pw in (tab._manual_cal_k_pw, tab._manual_cal_i_pw):
        assert pw.get_raw_value() == str(tmp_path / "a.cal")
    assert tab._cal_choice_lost
    qapp.processEvents()
    load()
    qapp.processEvents()                        # said once, not twice in a row
    assert tab._log.toPlainText().count(TabChart._lost_calibration_text()) == 1


@pytest.mark.parametrize("record", [
    {}, {"printtarg_fields": []},
    {"printtarg_fields": [{"flag": "-C", "value": False, "enabled": False}]},
    {"create_chart_settings": {"targen-e": {"enabled": True, "value": 4}}},
], ids=["empty", "no fields", "other fields", "other settings"])
def test_a_chart_record_that_does_not_name_them_answers_nothing(
        make, tmp_path, qapp, monkeypatch, windows, record):
    """A run is opened, then its chart. An older chart's record has no such
    rows; the question was dropped and nothing was said or asked."""
    tab = make()
    _screen(tab, tmp_path, *BOTH)
    _a_run(tab, tmp_path, monkeypatch)()
    f = tmp_path / "c.channels.json"
    f.write_text(json.dumps(record), encoding="utf-8")
    tab._apply_loaded_chart_settings(f)
    qapp.processEvents()
    assert _on(tab) == NONE and tab._cal_choice_lost
    assert tab._log.toPlainText().count(TabChart._lost_calibration_text()) == 1
    assert tab._refuse_a_lost_calibration_choice() and len(windows) == 1


@pytest.fixture
def runs(make, tmp_path, monkeypatch):
    """A tab, two real runs (the first stored with both on), and the order the
    app opens a run in: the main window loads it, then the tab saves the
    screen into it and loads it again."""
    tab = make()
    tab._file_mgr.set_target_name("P")
    project = tab._file_mgr.project()
    one, two = project.new_run(), project.new_run()
    for run, state in ((two, NONE), (one, BOTH)):
        _screen(tab, tmp_path, *state)
        meta = run.load_meta()
        meta.create_chart_settings = snapshot(tab)
        run.save_meta(meta)
    _screen(tab, tmp_path, *NONE)
    where = {"run": None}
    monkeypatch.setattr(tab, "_target_settings_store", lambda: where["run"])
    monkeypatch.setattr(tab, "_new_run_seed_path", lambda: None)

    def open_(run):
        where["run"] = run
        tab.load_target_settings()
        if run is not None:
            tab.save_target_settings(run)
        tab.load_target_settings()
    return tab, one, two, open_


def test_a_run_opened_as_the_app_opens_it_is_asked_about(runs, qapp, windows):
    tab, one, _two, open_ = runs
    open_(one)
    qapp.processEvents()
    stored = one.load_meta().create_chart_settings
    assert not stored["printtarg-K"]["enabled"]       # its own "off, off"
    assert not stored["printtarg-I"]["enabled"]
    assert tab._log.toPlainText().count(TabChart._lost_calibration_text()) == 1
    assert tab._refuse_a_lost_calibration_choice()
    assert not tab._refuse_a_lost_calibration_choice() and len(windows) == 1
    open_(one)                                        # answered is answered
    assert not tab._cal_choice_lost


def test_nobody_inherits_the_question(runs, tmp_path):
    tab, one, two, open_ = runs
    open_(one)
    assert tab._cal_choice_lost
    for other in (two, None):                         # another run, New run
        open_(other)
        assert not tab._cal_choice_lost
    open_(one)
    assert tab._cal_choice_lost                       # still its own
    tab._manual_cal_k_pw._enable_check.click()
    assert not tab._cal_choice_lost


def test_a_new_run_leaves_its_question_behind(runs, tmp_path):
    tab, _one, two, open_ = runs
    open_(None)
    _screen(tab, tmp_path, *BOTH)
    with tab._stored_values_go_in():
        pass
    assert tab._cal_choice_lost
    open_(two)
    open_(None)
    assert not tab._cal_choice_lost


def test_a_run_with_the_name_of_a_deleted_one_is_another(runs):
    import shutil
    tab, one, two, open_ = runs
    open_(one)
    gone = one.dir.with_name("gone")          # (kept, so its number is taken)
    one.dir.rename(gone)
    shutil.copytree(gone, one.dir)
    open_(one)
    assert not tab._cal_choice_lost


def test_real_values_for_the_run_end_the_question(runs, tmp_path):
    tab, one, two, open_ = runs
    open_(one)
    meta = one.load_meta()
    meta.create_chart_settings["printtarg-I"]["enabled"] = True
    one.save_meta(meta)
    tab.load_target_settings()
    assert _on(tab) == I and not tab._cal_choice_lost


def test_a_tick_set_by_the_program_is_not_a_users_choice(make, tmp_path):
    tab = make()
    _screen(tab, tmp_path, *I)
    tab._manual_cal_k_pw.set_user_enabled(True)
    assert tab._manual_cal_i_pw.is_enabled_by_user


def test_a_chart_record_with_a_clear_choice_settles_it(make, tmp_path, qapp,
                                                       monkeypatch):
    """Opening a run loads its settings and then its chart's own record."""
    tab = make()
    _screen(tab, tmp_path, *K)
    record = _the_charts_record(tab, tmp_path, monkeypatch)
    _screen(tab, tmp_path, *BOTH)
    _a_run(tab, tmp_path, monkeypatch)()
    record()
    qapp.processEvents()
    assert _on(tab) == K and not tab._cal_choice_lost
    assert TabChart._lost_calibration_text() not in tab._log.toPlainText()


@pytest.fixture
def windows(monkeypatch):
    shown = []

    class Info:
        def __init__(self, title, body, *_a, **_k):
            shown.append((title, body))

        def exec(self):
            return 0
    monkeypatch.setattr(TC, "InfoDialog", Info)
    return shown


def test_generate_asks_once(make, tmp_path, monkeypatch, windows):
    tab = make()
    built = []

    class Stop(Exception):
        pass

    def build(*_a):
        built.append(1)
        raise Stop
    monkeypatch.setattr(tab, "_log_chart_build", build)

    def generate():
        try:
            tab._on_generate()
        except Stop:
            pass
    _screen(tab, tmp_path, *BOTH)
    load = _a_saved_preset(tab, tmp_path, monkeypatch)
    load()
    generate()
    assert [w[0] for w in windows] == ["Which Calibration Option Do You Want?"]
    assert "No chart has been made yet" in windows[0][1] and not built
    generate()                        # both left off is an answer too
    assert len(windows) == 1 and built == [1]
    # a choice made before Generate is an answer as well
    _screen(tab, tmp_path, *BOTH)
    load()
    tab._manual_cal_k_pw._enable_check.click()
    assert _on(tab) == K
    generate()
    assert len(windows) == 1 and built == [1, 1]


def test_with_the_layout_engine_nobody_is_asked(make, tmp_path, monkeypatch,
                                                qapp, windows):
    tab = make(engine=True)
    _screen(tab, tmp_path, *BOTH)
    load = _a_run(tab, tmp_path, monkeypatch)
    load()
    assert tab._manual_panel_lays_out()
    qapp.processEvents()
    assert _on(tab) == NONE
    assert not tab._refuse_a_lost_calibration_choice() and not windows
    assert "calibration" not in tab._log.toPlainText().lower()


def test_a_path_in_only_one_of_the_two_decides(make, tmp_path, windows):
    for keep, clear, want in (("k", "i", K), ("i", "k", I)):
        tab = make()
        _screen(tab, tmp_path, *BOTH)
        pw = getattr(tab, f"_manual_cal_{clear}_pw")
        pw._control.blockSignals(True)
        pw._control.setText("")
        with tab._stored_values_go_in():
            pass
        assert _on(tab) == want and not tab._cal_choice_lost


def test_a_user_still_switches_the_other_one_off(make, tmp_path):
    tab = make()
    _screen(tab, tmp_path, *NONE)
    k, i = tab._manual_cal_k_pw, tab._manual_cal_i_pw
    k._enable_check.click()
    assert _on(tab) == K
    i._enable_check.click()
    assert _on(tab) == I
    k._enable_check.click()
    assert _on(tab) == K


def test_thin_spacers_do_not_eat_the_next_runs_row(make, tmp_path,
                                                   monkeypatch):
    """The same class of fault in printtarg's -n (no spacers), which switches
    -b (white spacers) off: a run with -b, opened over one with -n, lost it."""
    tab = make()
    n, b = tab._manual_n_pw, tab._manual_b_pw
    n.set_user_enabled(False)
    b.set_user_enabled(True)
    load = _a_run(tab, tmp_path, monkeypatch)
    n._enable_check.click()
    assert n.is_enabled_by_user and not b.is_enabled_by_user
    load()
    assert b.is_enabled_by_user and not n.is_enabled_by_user
    n._enable_check.click()                  # and by hand it works as before
    assert not b.is_enabled_by_user and not b.isEnabled()
