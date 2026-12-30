"""4.3.138: "Save M0, M1 and M2" for the i1Pro 3 is on for everybody, so the
owner of any other instrument must not notice it: no line in the log, no
folder, nothing in a preset, a default or a build record, no other window."""
from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from workflow import i1pro3_conditions as C                  # noqa: E402

#: the setting as a new user has it
ON = {C.SETTING: True}


class _S(dict):
    def get(self, k, d=None):
        return super().get(k, d)


def _ti3(path: Path, rows=((1, "A1", 50.0), (2, "A2", 20.0))) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "CTI3   \n\nDEVICE_CLASS \"OUTPUT\"\nCOLOR_REP \"iRGB_XYZ\"\n"
        "NUMBER_OF_FIELDS 8\nBEGIN_DATA_FORMAT\n"
        "SAMPLE_ID SAMPLE_LOC RGB_R RGB_G RGB_B XYZ_X XYZ_Y XYZ_Z\n"
        f"END_DATA_FORMAT\nNUMBER_OF_SETS {len(rows)}\nBEGIN_DATA\n"
        + "".join(f'{i} "{loc}" {v} {v} {v} {v} {v} {v}\n' for i, loc, v in rows)
        + "END_DATA\n", encoding="utf-8")
    return path


# ---- averaging --------------------------------------------------------------

def test_averaging_reads_without_m1_and_m2_says_nothing(tmp_path, monkeypatch):
    from ui.tabs.tab_measure import TabMeasure
    said = []
    tab = SimpleNamespace(_settings=_S(ON),
                          _log=SimpleNamespace(appendPlainText=said.append))
    monkeypatch.setattr(C, "average_conditions",
                        lambda *a, **k: said.append("averaged"))
    reads = [_ti3(tmp_path / f"runs/run1/reads/read{n}.ti3") for n in (1, 2)]
    out = _ti3(tmp_path / "runs/run1/P.ti3")
    TabMeasure._average_the_conditions(tab, out, reads, "mean")
    assert said == []


# ---- the Measure log --------------------------------------------------------

@pytest.fixture
def manager(qapp):
    from tests.test_i1pro3_conditions_beta_option import _Runner
    from workflow.measure_manager import MeasureManager
    return MeasureManager(_Runner())


@pytest.mark.parametrize("model", [
    "GretagMacbeth SpectroScanT", "X-Rite ColorMunki", "GretagMacbeth i1 Pro",
    "X-Rite i1 Pro 2", "X-Rite DTP41"])
@pytest.mark.parametrize("why", ["mode", "files", "filter", "instrument"])
def test_the_log_says_nothing_with_another_instrument(manager, model, why, tmp_path):
    said = []
    manager._engine_model = model
    manager._conditions_made_dir = tmp_path / "conditions"
    manager._conditions_made_dir.mkdir()
    manager._on_conditions_event({"active": False, "why": why}, said.append)
    assert said == []
    assert not (tmp_path / "conditions").exists()


def test_an_i1pro3_is_told_why(manager):
    said = []
    manager._engine_model = "X-Rite i1 Pro 3"
    manager._on_conditions_event({"active": False, "why": "mode"}, said.append)
    assert len(said) == 1


# ---- the folder -------------------------------------------------------------

@pytest.mark.parametrize("written", [False, True])
def test_a_reader_that_ends_early_leaves_no_empty_folder(
        qapp, tmp_path, monkeypatch, written):
    """...also when it never named its instrument; a folder with readings in it
    stays."""
    from tests import test_i1pro3_conditions_beta_option as B
    folder = tmp_path / "conditions"
    finish = []
    run = B._Runner.run

    def keep(self, *a, **k):
        finish.extend([x for x in (*a, *k.values())
                       if getattr(x, "__name__", "") == "_on_finish"])
        return run(self, *a, **k)
    monkeypatch.setattr(B._Runner, "run", keep)
    B._args(tmp_path, monkeypatch, folder)
    assert folder.is_dir() and finish
    if written:
        (folder / "x-M1.ti3").write_text("x", encoding="utf-8")
    finish[0](0)
    assert folder.exists() is written


# ---- presets, defaults and the build record ---------------------------------

def test_build_from_is_stored_only_where_it_is_shown(tmp_path):
    from ui.tabs.tab_profile import TabProfile
    tab = SimpleNamespace(_settings=_S(ON), _build_from="", _cond_combo=object(),
                          _ti3_path=_ti3(tmp_path / "runs/run1/P.ti3"))
    for name in ("_conditions_on", "_conditions_kept", "_build_from_suffix"):
        setattr(tab, name, lambda _n=name: getattr(TabProfile, _n)(tab))
    preset: dict = {}
    TabProfile._build_from_for_store(tab, preset)
    assert preset == {}
    assert TabProfile._built_from_record(tab) == {}
    assert tab._build_from_suffix() == ""
    kept: dict = {}
    TabProfile._carry_build_from(tab, SimpleNamespace(load_meta=lambda: None), kept)
    assert kept == {}


# ---- the window before a verification ---------------------------------------

@pytest.mark.parametrize("instrument,dual,beta,wanted", [
    ("X-Rite i1Pro", None, "", False),          # one condition: nothing kept
    ("X-Rite i1Pro 2", True, "M1", False),      # an i1Pro 2, its dual scan off
    ("X-Rite i1Pro 3", None, "M1", None),       # it may be the i1Pro 3 again
])
def test_the_window_speaks_of_kept_readings_only_where_there_can_be_any(
        instrument, dual, beta, wanted):
    from ui.verify_mode_ui import VerifyModeMixin
    from workflow import verify_mode as V
    from workflow.dual_scan import session as D
    pm = V.ProfileMode("M1", "run1", instrument, dual, False, beta)
    tab = SimpleNamespace(
        _settings=_S({**ON, D.SETTING: D.CHOICE_OFF}),
        _vm_state={"pm": pm, "kind": V.KIND_I1PRO},
        _engine_selected=lambda: True, _vm_known_model=lambda: None)
    assert VerifyModeMixin._vm_keeps(tab, "M0") is wanted


@pytest.mark.parametrize("instrument,offered", [
    ("X-Rite ColorMunki", False), ("GretagMacbeth i1 Pro", False), ("X-Rite i1 Pro 2", False),
    ("", False), ("X-Rite i1 Pro 3", True)])
def test_a_saved_default_of_m1_stops_no_other_instruments_build(tmp_path, instrument, offered):
    from ui.tabs.tab_profile import BUILD_FROM_DEFAULT_KEY, TabProfile
    ti3 = _ti3(tmp_path / "runs/run1/P.ti3")
    ti3.write_text(ti3.read_text(encoding="utf-8").replace(
        "NUMBER_OF_FIELDS", f'TARGET_INSTRUMENT "{instrument}"\nNUMBER_OF_FIELDS', 1), encoding="utf-8")
    tab = SimpleNamespace(_settings=_S({**ON, BUILD_FROM_DEFAULT_KEY: "M1"}),
                          _build_from_due=True, _build_from="", _ti3_path=ti3)
    tab._i1pro3_should_have_them = lambda t: TabProfile._i1pro3_should_have_them(tab, t)
    TabProfile._resolve_build_from_default(tab)
    assert tab._build_from == ("M1" if offered else "")
