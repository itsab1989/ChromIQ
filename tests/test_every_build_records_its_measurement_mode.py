"""Every profile build records its measurement mode (Basti, 2026-11-30).

With the Beta "X-Rite i1Pro 3 and i1Pro 2: keep M0, M1 and M2 from every
scan" on OR off, a build writes ``profile_build["measurement_mode"]`` into its
run's ``meta.json``: the mode the readings file says (M0, M1, M2), how that is
known, and for an i1Pro 2 whether the readings came from a dual scan. A file
that says nothing gets "not recorded", never a guess
(`workflow.measurement_mode`).

Recording only, in this step: the record is a key of its own, nothing reads
it, and the reports (measurement_report_limits.md §62, like with like) are
byte for byte what they were. These tests hold both halves.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core.file_manager import Run, RunMeta  # noqa: E402
from workflow import i1pro3_conditions as C  # noqa: E402
from workflow import measurement_mode as MM  # noqa: E402

I1PRO3 = "X-Rite i1 Pro 3"
I1PRO2 = "X-Rite i1 Pro 2"


def _head(path: Path, **kw) -> Path:
    """Put header keywords after the file's first line (as ChromIQ does)."""
    lines = path.read_text(encoding="latin-1").splitlines()
    add = []
    for k, v in kw.items():
        add += [f'KEYWORD "{k}"', f'{k} "{v}"']
    lines[1:1] = add
    path.write_text("\n".join(lines) + "\n", encoding="latin-1")
    return path


def _instrument(path: Path, name: str) -> Path:
    text = path.read_text(encoding="latin-1")
    if "TARGET_INSTRUMENT" in text:
        import re
        text = re.sub(r'(?m)^TARGET_INSTRUMENT .*$',
                      f'TARGET_INSTRUMENT "{name}"', text)
        path.write_text(text, encoding="latin-1")
        return path
    lines = text.splitlines()
    lines[1:1] = [f'TARGET_INSTRUMENT "{name}"']
    path.write_text("\n".join(lines) + "\n", encoding="latin-1")
    return path


def _built(tmp_path, qtbot, *, instrument=I1PRO3, beta=False, **kw):
    """A colprof build in the Build Profile tab (colprof itself does not
    run: `_note_a_colprof_build` is what follows a finished build)."""
    from tests.test_the_new_profile_engine_is_one_switch import (
        _run_with_ti3, _tab)
    prefs = {"profile_engine_beta": False}
    if beta:
        prefs[C.SETTING] = True
    tab = _tab(tmp_path, **prefs)
    qtbot.addWidget(tab)
    run, ti3 = _run_with_ti3(tab, tmp_path)
    _instrument(ti3, instrument)
    if kw:
        _head(ti3, **kw)
    tab.set_ti3_path(ti3, propagate=False)
    tab._active_params = tab._collect_params("guided")
    tab._note_a_colprof_build(ti3.with_suffix(".icc"))
    return run, ti3, run.load_meta().profile_build


# ---------------------------------------------------------------------------
# what each build records, with the Beta OFF
# ---------------------------------------------------------------------------

def test_an_i1pro3_m0_build(tmp_path, qtbot):
    run, ti3, rec = _built(tmp_path, qtbot, MEASUREMENT_CONDITION="M0",
                           MEASUREMENT_CONDITION_SOURCE="INSTRUMENT_DEFAULT")
    assert rec[MM.MODE_KEY] == {
        "mode": "M0", "from": "MEASUREMENT_CONDITION", "file": ti3.name,
        "source": "INSTRUMENT_DEFAULT", "instrument": I1PRO3}
    # the Beta's own key, the one the reports read, is NOT written
    assert C.BUILT_FROM_KEY not in rec
    assert C.profile_condition(run) == ""
    assert MM.recorded_mode(run)["mode"] == "M0"


def test_an_m1_build(tmp_path, qtbot):
    run, ti3, rec = _built(tmp_path, qtbot, MEASUREMENT_CONDITION="M1")
    assert rec[MM.MODE_KEY]["mode"] == "M1"
    assert rec[MM.MODE_KEY]["from"] == "MEASUREMENT_CONDITION"
    assert "source" not in rec[MM.MODE_KEY]
    assert C.BUILT_FROM_KEY not in rec
    assert C.profile_condition(run) == ""


def test_an_i1pro2_dual_scan_build(tmp_path, qtbot):
    _run, _ti3, rec = _built(
        tmp_path, qtbot, instrument=I1PRO2, MEASUREMENT_CONDITION="M0",
        CHROMIQ_DUAL_SCAN="1", CHROMIQ_DUAL_SCALE="1.0450",
        CHROMIQ_DUAL_CHOSEN="M1")
    mode = rec[MM.MODE_KEY]
    assert mode["mode"] == "M0"           # the main file: the lamp pass
    assert mode["dual_scan"] is True
    assert mode["dual_scale"] == 1.045
    assert mode["instrument"] == I1PRO2


def test_an_i1pro2_single_pass_build_says_so(tmp_path, qtbot):
    _run, _ti3, rec = _built(tmp_path, qtbot, instrument=I1PRO2,
                             MEASUREMENT_CONDITION="M0")
    assert rec[MM.MODE_KEY]["dual_scan"] is False


def test_a_plain_chartread_build_is_not_guessed(tmp_path, qtbot):
    """Stock chartread writes no condition: "not recorded", not 4.3.40's
    assumed M0; and an instrument that has no dual scan is not asked."""
    _run, ti3, rec = _built(tmp_path, qtbot, instrument="X-Rite ColorMunki")
    assert rec[MM.MODE_KEY] == {"mode": MM.NOT_RECORDED, "file": ti3.name,
                                "instrument": "X-Rite ColorMunki"}


def test_an_unknown_value_is_not_recorded_as_a_mode(tmp_path, qtbot):
    _run, _ti3, rec = _built(tmp_path, qtbot, MEASUREMENT_CONDITION="D65")
    assert rec[MM.MODE_KEY]["mode"] == MM.NOT_RECORDED


@pytest.mark.parametrize("filter_word, want", [
    ("No", "M0"), ("D50", "M1"), ("UVcut", "M2"), (None, MM.NOT_RECORDED)])
def test_an_i1profiler_import(tmp_path, filter_word, want):
    """The import writes the condition its export states
    (`reference_convert.finalize_converted_ti3`); the record follows it, and
    an export that does not say gives "not recorded"."""
    from tests.test_profile_engine import write_synth_ti3
    from workflow.reference_convert import finalize_converted_ti3
    ti3 = write_synth_ti3(tmp_path / "imp.ti3", "iRGB",
                          ["RGB_R", "RGB_G", "RGB_B"], True)
    src = tmp_path / "imp.txt"
    source = (f'MEASUREMENT_SOURCE "Illumination=D50 ObserverAngle=2 '
              f'WhiteBase=Abs Filter={filter_word}"\n' if filter_word else "")
    src.write_text('CGATS.17\nINSTRUMENTATION "i1Pro 3"\n' + source
                   + 'BEGIN_DATA_FORMAT\nSAMPLE_ID\nEND_DATA_FORMAT\n',
                   encoding="utf-8")
    finalize_converted_ti3(ti3, src)
    rec = MM.mode_record(ti3)
    assert rec["mode"] == want
    if filter_word:
        assert rec["from"] == "MEASUREMENT_CONDITION"
    else:
        assert "from" not in rec


def test_no_readings_file_records_nothing(tmp_path):
    assert MM.mode_record(None) == {}
    assert MM.mode_record(tmp_path / "gone.ti3") == {}


# ---------------------------------------------------------------------------
# the Beta ON: its own record is unchanged, and the two agree
# ---------------------------------------------------------------------------

TI3 = """CTI3
DESCRIPTOR "x"
TARGET_INSTRUMENT "X-Rite i1 Pro 3"
{head}
NUMBER_OF_FIELDS 8
BEGIN_DATA_FORMAT
SAMPLE_ID SAMPLE_LOC RGB_R RGB_G RGB_B XYZ_X XYZ_Y XYZ_Z
END_DATA_FORMAT
NUMBER_OF_SETS 3
BEGIN_DATA
1 "A1" 100 100 100 {w} {w} {w}
2 "A2" 0 0 0 2 2 2
3 "A3" 100 0 0 40 20 5
END_DATA
"""

M0_HEAD = 'KEYWORD "MEASUREMENT_CONDITION"\nMEASUREMENT_CONDITION "M0"'


def _ti3(p: Path, w="85", head=M0_HEAD) -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(TI3.format(w=w, head=head), encoding="latin-1")
    return p


def _pair(main: Path, cond: str, w: str) -> Path:
    h = C.data_block_hash(main)
    dst = Run.for_dir(main.parent).condition_ti3(cond, measurement=main)
    return _ti3(dst, w=w, head=(
        f'KEYWORD "MEASUREMENT_CONDITION"\nMEASUREMENT_CONDITION "{cond}"\n'
        f'KEYWORD "CHROMIQ_CONDITION_OF"\nCHROMIQ_CONDITION_OF "{h}"'))


def test_a_build_from_a_condition_file_records_its_mode(tmp_path):
    run = Run.for_dir(tmp_path / "Paper" / "runs" / "run1")
    main = _ti3(run.dir / "Paper.ti3")
    m1 = _pair(main, "M1", "90")
    rec = MM.mode_record(m1, main=main, run_dir=run.dir)
    assert rec["mode"] == "M1"
    assert rec["file"] == f"{C.CONDITION_DIRNAME}/{m1.name}"
    assert rec["instrument"] == I1PRO3


def test_a_main_file_without_a_keyword_is_known_by_its_pair(tmp_path):
    """An M1 session that ended abnormally leaves an unrecorded main beside
    its M0 and M2 siblings (review F1): the main is the third."""
    run = Run.for_dir(tmp_path / "Paper" / "runs" / "run1")
    main = _ti3(run.dir / "Paper.ti3", head="")
    _pair(main, "M0", "85")
    _pair(main, "M2", "80")
    rec = MM.mode_record(main, run_dir=run.dir)
    assert rec["mode"] == "M1" and rec["from"] == MM.FROM_PAIR
    _pair(main, "M1", "88")                      # all three: it cannot say
    assert MM.mode_record(main)["mode"] == MM.NOT_RECORDED


def test_the_second_record_only_where_there_was_a_choice(tmp_path, qtbot):
    """4.3.138: the setting is on for everybody; a measurement in one condition records its
    mode, and no "built from" of a choice nobody had."""
    run, _ti3_, rec = _built(tmp_path, qtbot, beta=True,
                             MEASUREMENT_CONDITION="M0")
    assert C.BUILT_FROM_KEY not in rec
    assert rec[MM.MODE_KEY]["mode"] == "M0"
    assert C.profile_condition(run) == ""


# ---------------------------------------------------------------------------
# old runs, and the reports
# ---------------------------------------------------------------------------

def test_an_old_run_loads_without_the_record(tmp_path):
    run = Run.for_dir(tmp_path / "Old" / "runs" / "run1")
    run.dir.mkdir(parents=True)
    run.save_meta(RunMeta.from_dict({
        "run_id": "run1",
        "profile_build": {"builder": "colprof", "profile": "Old.icc"}}))
    assert MM.recorded_mode(run) == {}
    assert C.profile_condition(run) == ""
    assert run.load_meta().profile_build == {"builder": "colprof",
                                             "profile": "Old.icc"}


def _report_bytes(target: Path) -> bytes:
    from workflow import measurement_report as MR
    rep = MR.build_report(target)
    return json.dumps(rep, sort_keys=True, default=str).encode("utf-8")


@pytest.mark.parametrize("beta", [False, True])
@pytest.mark.parametrize("mode", ["M0", "M1", "M2", MM.NOT_RECORDED])
def test_reports_are_byte_identical_with_and_without_the_record(
        tmp_path, monkeypatch, beta, mode):
    """The same run, the same readings: a report of the profiling
    measurement and of a verification, built with a profile record that has
    no mode and with one that has each mode. Same bytes."""
    monkeypatch.setattr(C, "beta_on", lambda: beta)
    run = Run.for_dir(tmp_path / "Paper" / "runs" / "run1")
    run.dir.mkdir(parents=True)
    run.save_meta(run.load_meta())
    main = _ti3(run.dir / "Paper.ti3")
    ver = _ti3(run.verifications_dir / "2026-11-30_120000"
               / "Paper-verify.ti3", w="84")
    for f in (main, ver):
        _pair(f, "M1", "90")
        _pair(f, "M2", "80")
    base = {"builder": "colprof", "profile": "Paper.icc"}
    run.record_profile_build(dict(base))
    before = [_report_bytes(main), _report_bytes(ver)]
    run.record_profile_build({**base, MM.MODE_KEY: {
        "mode": mode, "file": "Paper.ti3", "instrument": I1PRO3}})
    after = [_report_bytes(main), _report_bytes(ver)]
    assert after == before


# ---------------------------------------------------------------------------
# review of 6e60e9315: the tab's choice of readings, imports, merges
# ---------------------------------------------------------------------------

def test_the_tab_records_the_condition_file_build_from_chose(tmp_path,
                                                             qtbot):
    """Beta on, "Build from" M1: the record names the M1 readings and the
    conditions/<hash>-M1.ti3 file the build read, not the measurement."""
    from core.file_manager import Project
    from tests.test_engine_v2_options import _tab
    from tests.test_i1pro3_conditions_files import _sibling, _write
    tab = _tab(tmp_path, profile_engine_beta=False, **{C.SETTING: True})
    qtbot.addWidget(tab)
    root = tmp_path / "out"
    tab._settings.set("custom_output_path", str(root))
    run = Project.create(root / "Paper", "Paper").current_run()
    main = _write(run.measurement_ti3)
    run.save_meta(run.load_meta())
    m1 = _sibling(main, "M1")
    _sibling(main, "M2")
    tab._settings.set("target_name", "Paper")
    tab.set_ti3_path(main, propagate=False)
    tab._on_build_from_chosen(tab._cond_combo.findData("M1"))
    tab._active_params = tab._collect_params("guided")
    assert tab._active_params.readings_from == m1
    tab._note_a_colprof_build(main.with_suffix(".icc"))
    rec = run.load_meta().profile_build
    assert rec[MM.MODE_KEY]["mode"] == "M1"
    assert rec[MM.MODE_KEY]["file"] == f"conditions/{m1.name}"
    assert rec[C.BUILT_FROM_KEY] == "M1"
    # ...and without the build's parameters (a direct call), the same
    tab._active_params = None
    tab._note_a_colprof_build(main.with_suffix(".icc"))
    rec = run.load_meta().profile_build
    assert rec[MM.MODE_KEY]["file"] == f"conditions/{m1.name}"


@pytest.mark.parametrize("marker", [
    {"CHROMIQ_I1P_INSTRUMENT": "i1Pro 2"},
    {"CHROMIQ_MEASURED": "2026-11-30"},
])
def test_an_i1pro2_import_is_not_said_to_be_one_pass(tmp_path, marker):
    """i1Profiler reads M1 with its own dual scan and leaves no ChromIQ
    keyword: "dual_scan: false" would be a guess, so it is left out."""
    ti3 = _ti3(tmp_path / "imp.ti3", head='KEYWORD "MEASUREMENT_CONDITION"\n'
               'MEASUREMENT_CONDITION "M1"')
    _instrument(ti3, I1PRO2)
    _head(ti3, **marker)
    rec = MM.mode_record(ti3)
    assert rec["mode"] == "M1" and rec["imported"] is True
    assert "dual_scan" not in rec


def test_an_i1pro2_import_through_the_converter(tmp_path):
    from tests.test_profile_engine import write_synth_ti3
    from workflow.reference_convert import finalize_converted_ti3
    ti3 = write_synth_ti3(tmp_path / "imp.ti3", "iRGB",
                          ["RGB_R", "RGB_G", "RGB_B"], True)
    src = tmp_path / "imp.txt"
    src.write_text('CGATS.17\nINSTRUMENTATION "i1Pro 2"\nMEASUREMENT_SOURCE '
                   '"Illumination=D50 ObserverAngle=2 WhiteBase=Abs '
                   'Filter=D50"\nBEGIN_DATA_FORMAT\nSAMPLE_ID\n'
                   'END_DATA_FORMAT\n', encoding="utf-8")
    finalize_converted_ti3(ti3, src)
    rec = MM.mode_record(ti3)
    assert rec["mode"] == "M1" and rec.get("imported") is True
    assert "dual_scan" not in rec


def _input(tmp_path, name, *, cond="M0", dual=False, inst=I1PRO2, w="85"):
    head = (f'KEYWORD "MEASUREMENT_CONDITION"\nMEASUREMENT_CONDITION "{cond}"'
            if cond else "")
    p = _ti3(tmp_path / name, w=w, head=head)
    _instrument(p, inst)
    if dual:
        _head(p, CHROMIQ_DUAL_SCAN="1", CHROMIQ_DUAL_SCALE="1.0450")
    return p


def _merged(tmp_path, fresh):
    """merged.ti3 as `average -m` leaves it: the FRESH file's header."""
    m = tmp_path / "merged.ti3"
    m.write_bytes(fresh.read_bytes())
    return m


def test_a_merge_of_agreeing_inputs_records_their_mode(tmp_path):
    fresh = _input(tmp_path, "fresh.ti3", cond="M1", dual=True)
    pre = _input(tmp_path, "pre.ti3", cond="M1", dual=True, w="80")
    rec = MM.mode_record(_merged(tmp_path, fresh),
                         inputs=[fresh, pre])
    assert rec["mode"] == "M1" and rec["from"] == MM.FROM_INPUTS
    assert rec["dual_scan"] is True and rec["dual_scale"] == 1.045
    assert [i["file"] for i in rec["inputs"]] == ["fresh.ti3", "pre.ti3"]


def test_a_merge_of_single_pass_and_dual_scan_is_mixed(tmp_path):
    fresh = _input(tmp_path, "fresh.ti3", dual=True)
    pre = _input(tmp_path, "pre.ti3", dual=False, w="80")
    merged = _merged(tmp_path, fresh)
    # the merged header alone would say "dual scan" for all of it
    assert MM.mode_record(merged)["dual_scan"] is True
    rec = MM.mode_record(merged, inputs=[fresh, pre])
    assert rec["mode"] == "M0"
    assert rec["dual_scan"] == MM.MIXED
    assert "dual_scale" not in rec
    assert [i.get("dual_scan") for i in rec["inputs"]] == [True, False]


def test_a_merge_of_recorded_and_unrecorded_is_mixed(tmp_path):
    fresh = _input(tmp_path, "fresh.ti3", cond="M0")
    pre = _input(tmp_path, "pre.ti3", cond="", w="80")
    rec = MM.mode_record(_merged(tmp_path, fresh), inputs=[fresh, pre])
    assert rec["mode"] == MM.MIXED and "from" not in rec
    assert [i["mode"] for i in rec["inputs"]] == ["M0", MM.NOT_RECORDED]


def test_the_tab_asks_both_inputs_of_a_refinement_merge(tmp_path, qtbot,
                                                        monkeypatch):
    """The build reads merged.ti3 (`_apply_preconditioning_merge`); the
    record asks the fresh measurement and the pre-conditioning data."""
    from tests.test_the_new_profile_engine_is_one_switch import (
        _run_with_ti3, _tab)
    from ui.tabs import tab_profile as tp
    tab = _tab(tmp_path, profile_engine_beta=False)
    qtbot.addWidget(tab)
    run, ti3 = _run_with_ti3(tab, tmp_path)
    _instrument(ti3, I1PRO2)
    _head(ti3, MEASUREMENT_CONDITION="M0", CHROMIQ_DUAL_SCAN="1")
    pre = tmp_path / "pre" / "preconditioning.ti3"
    pre.parent.mkdir()
    pre.write_bytes(ti3.read_bytes().replace(b'KEYWORD "CHROMIQ_DUAL_SCAN"\n'
                                             b'CHROMIQ_DUAL_SCAN "1"\n', b""))
    tab._settings.set("chromiq_refinement", True)
    tab.set_ti3_path(ti3, propagate=False)
    tab._preconditioning_source = pre

    def _fake_merge(fresh, src, out, **_k):
        Path(out).write_bytes(Path(fresh).read_bytes())
        return 3

    monkeypatch.setattr(tp, "merge_preconditioning", _fake_merge)
    params = tab._apply_preconditioning_merge(tab._collect_params("guided"))
    assert params.ti3_path == run.merged_ti3
    tab._active_params = params
    tab._note_a_colprof_build(run.merged_ti3.with_suffix(".icc"))
    rec = run.load_meta().profile_build[MM.MODE_KEY]
    assert rec["file"] == run.merged_ti3.name
    assert rec["mode"] == "M0"
    assert rec["dual_scan"] == MM.MIXED
    assert len(rec["inputs"]) == 2


def test_a_scale_that_is_not_a_number_is_left_out(tmp_path):
    p = _input(tmp_path, "nan.ti3")
    _head(p, CHROMIQ_DUAL_SCAN="1", CHROMIQ_DUAL_SCALE="nan")
    rec = MM.mode_record(p)
    assert rec["dual_scan"] is True and "dual_scale" not in rec


def test_a_file_without_a_keyword_is_hashed_once(tmp_path, monkeypatch):
    run = Run.for_dir(tmp_path / "Paper" / "runs" / "run1")
    main = _ti3(run.dir / "Paper.ti3", head="")
    _pair(main, "M0", "85")
    _pair(main, "M2", "80")
    calls = []
    real = C.data_block_hash
    monkeypatch.setattr(C, "data_block_hash",
                        lambda p: calls.append(p) or real(p))
    assert MM.mode_record(main)["mode"] == "M1"
    assert len(calls) == 1
