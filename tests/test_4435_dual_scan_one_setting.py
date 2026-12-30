"""2026-12-28: the i1Pro 2 dual scan leaves Beta and has ONE setting of its own, Preferences >
Measurement: "Only when M1 or M2 is chosen" (default) / "Always" / "Off"
(docs/design/i1pro2_dual_scan.md section 31; the owner, 2026-12-27 and 2026-12-28).

* the whole migration table;
* SILENCE for everybody who chooses neither M1 / M2 nor "Always": on the real Measure tab,
  for every instrument, chart kind and run type, in GUIDED and in MANUAL, the default gives
  the reader the arguments that "Off" gives it, and no note, no question, no refusal, no
  log line. What "Off" gives is pinned literally (no --dual, no conditions folder, the
  row's own -F), so the two cannot drift together;
* the dual scan and the i1Pro 3 option work without each other;
* "Off" hides no M1 / M2 that exist, and a dual measurement continues as one, with a note;
* the one note on a chart in fixed order.

No instrument, no reader process.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QSettings                       # noqa: E402
from PyQt6.QtWidgets import QApplication                 # noqa: E402

from tests.test_4417_226_measure_ui import (_TABS, _TI2, _TI3, _Settings,  # noqa: E402,F401
                                            _no_session_outlives_its_test, _write)
from tests.test_i1pro3_conditions_files import _write as _spectral_ti3  # noqa: E402
from tests.test_dual_final_fix_4349 import _partial_pair, _ti3 as _dual_ti3  # noqa: E402
from workflow import i1pro3_conditions as C              # noqa: E402
from workflow import measurement_messages as M           # noqa: E402
from workflow.dual_scan import instrument_model as IM    # noqa: E402
from workflow.dual_scan import session as D              # noqa: E402

CAPS = frozenset({"i1pro2_dual_conditions", "i1pro2_dual_scan", "i1io_table_dual",
                  "i1pro3_conditions"})


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    yield QApplication.instance() or QApplication([])


# ---- the migration ---------------------------------------------------------------------

@pytest.mark.parametrize("cond,dual,mode,want", [
    (True, True, "always", "always"),       # it really ran for every strip
    (True, True, "m1_m2", "m1_m2"),
    (True, True, None, "m1_m2"),            # the Beta's own default
    (True, False, "always", "m1_m2"),       # only the i1Pro 3 option
    (True, None, None, "m1_m2"),
    (False, True, "always", "m1_m2"),       # the dual switch had no effect alone
    (False, True, "m1_m2", "m1_m2"),
    (False, False, "always", "m1_m2"),      # Preferences wrote the mode for everybody
    (None, None, None, "m1_m2"),            # a new store
])
def test_the_migration_table(tmp_path, cond, dual, mode, want):
    from core.settings import SETTINGS_SCHEMA, AppSettings
    old = {"i1pro3_conditions_beta": cond, D.OLD_SETTING: dual, D.OLD_MODE_SETTING: mode}
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "p.ini"), QSettings.Format.IniFormat)
    s._qs.setValue("settings_schema", 40)
    for k, v in old.items():
        if v is not None:
            s._qs.setValue(k, v)
    s.migrate()
    assert D.choice(s) == want
    assert D.switched_on(s)                                     # nobody lands on "off"
    assert int(s._qs.value("settings_schema")) == SETTINGS_SCHEMA >= 41
    for k, v in old.items():                                    # the old keys are kept
        if v is None:
            assert s._qs.value(k, None) is None, k
        else:
            assert str(s._qs.value(k)).lower() == str(v).lower(), k
    # the i1Pro 3 option stays exactly as it was; nothing stored is "Always" since 4.3.138
    assert C.stored_value(s) is (True if cond is None else bool(cond))


@pytest.mark.parametrize("own", D.CHOICES)
def test_a_choice_already_made_is_never_migrated_over(tmp_path, own):
    from core.settings import AppSettings
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "p.ini"), QSettings.Format.IniFormat)
    for k, v in (("settings_schema", 40), ("i1pro3_conditions_beta", True),
                 (D.OLD_SETTING, True), (D.OLD_MODE_SETTING, "always"), (D.SETTING, own)):
        s._qs.setValue(k, v)
    s.migrate()
    assert D.choice(s) == own


# ---- silence ----------------------------------------------------------------------------

#: (id, USB family, the model remembered from an earlier read's report)
INSTRUMENTS = [
    ("nothing attached or known", None, ""),
    ("an i1Pro on USB, 1 or 2", IM.FAMILY_I1PRO, ""),
    ("i1Pro 2", IM.FAMILY_I1PRO, "i1Pro2"),
    ("i1Pro 1", IM.FAMILY_I1PRO, "i1Pro"),
    ("i1Pro 3", IM.FAMILY_I1PRO3, "i1Pro3"),
    ("ColorMunki", IM.FAMILY_OTHER, "ColorMunki"),
]
KINDS = ("profiling", "refinement", "verification", "calibration", "fixed order",
         "i1iO table chart", "CR30 chart")


def _chart(tmp_path: Path, kind: str) -> Path:
    folder, stem = {"calibration": ("cal", "Proj-cal"),
                    "refinement": ("runs/run2", "Proj"),
                    "verification": ("runs/run1/verifications", "Proj-verify")}.get(
                        kind, ("runs/run1", "Proj"))
    d = tmp_path / "Proj" / folder
    d.mkdir(parents=True)
    ti1 = d / f"{stem}.ti1"
    ti1.touch()
    _write(d / f"{stem}.ti2", _TI2, 504, "")
    text = (d / f"{stem}.ti2").read_text(encoding="utf-8")
    if kind != "fixed order" and "RANDOM_START" not in text:
        (d / f"{stem}.ti2").write_text(
            text.replace("NUMBER_OF_FIELDS", 'RANDOM_START "7"\nNUMBER_OF_FIELDS', 1),
            encoding="utf-8")
    return ti1


def _made_for(ti1: Path, instrument: str) -> None:
    ti2 = ti1.with_suffix(".ti2")
    text = ti2.read_text(encoding="utf-8")
    assert "TARGET_INSTRUMENT" not in text
    ti2.write_text(text.replace("NUMBER_OF_FIELDS", f'TARGET_INSTRUMENT "{instrument}"\n'
                                "NUMBER_OF_FIELDS", 1), encoding="utf-8")


class _Asked(AssertionError):
    pass


def _tab(monkeypatch, setting, instrument, *, mode="manual", row=None, ti1=None, kind="",
         **over):
    """A real Measure tab. *row*: the filter row's value (None: not ticked)."""
    from core.argyll_runner import ArgyllRunner
    from ui.tabs.tab_measure import TabMeasure
    _id, family, model = instrument
    monkeypatch.setattr(IM, "attached_family", lambda: family)
    d = {"chartread_engine": "chromiq", D.SETTING: setting, **over}
    if model:
        d.update({IM.SETTING: IM.kind_of(model), IM.SETTING_NAME: model,
                  IM.SETTING_SOURCE: "reported"})
    s = _Settings(**d)
    tab = TabMeasure(ArgyllRunner(s), s)
    _TABS.append(tab)
    monkeypatch.setattr(tab, "_dual_caps", lambda: CAPS)
    monkeypatch.setattr(tab, "_engine_selected", lambda: True)
    monkeypatch.setattr(tab, "_current_mode", lambda: mode)
    monkeypatch.setattr(tab, "_measure_filter_code",
                        lambda *a, **k: row if mode == "manual" else None)
    if kind == "i1iO table chart":
        monkeypatch.setattr(tab, "_chart_is_an_i1io_chart", lambda *a, **k: True)
    if kind == "CR30 chart":
        monkeypatch.setattr(tab, "_chart_is_cr30", lambda *a, **k: True)
    if ti1 is not None:
        tab.set_ti1_path(ti1)
    return tab


def _what_start_does(tab, ti1, row, monkeypatch, caplog):
    """Everything the dual scan could change about one START."""
    from workflow.measure_manager import MeasureParams

    def _ask(*a, **k):
        raise _Asked("the question which instrument this is")
    said = []
    monkeypatch.setattr(tab, "_dual_ask_model", _ask)
    monkeypatch.setattr(tab, "_say_on_screen", lambda *a, **k: said.append(a))
    p = MeasureParams(ti1_path=str(ti1))
    p.extra_args = ("-F %s " % row if row else "") + "-T 0.7"
    p.engine_condition_dir = tab._condition_dir_for(p)
    caplog.clear()
    before = tab._log.toPlainText()
    with caplog.at_level(logging.INFO):
        out = {"note": tuple(tab._dual_note_now()),
               "cancelled": tab._dual_question_cancelled(),
               "blocked": tab._blocked_by_dual_scan()}
        tab._apply_dual_scan(p)
        tab._log_dual_decision()
    auto = tab._bidir_auto_decision()
    out.update(args=p.extra_args, dual=p.engine_dual_args, folder=p.engine_condition_dir,
               auto=auto, said=said,
               text=tab._log.toPlainText()[len(before):],
               app_log=[r.getMessage() for r in caplog.records
                        if "dual scan" in r.getMessage().lower()])
    return out


@pytest.mark.parametrize("mode", ["guided", "manual"])
@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("instrument", INSTRUMENTS, ids=[i[0] for i in INSTRUMENTS])
def test_nobody_who_asks_for_no_m1_or_m2_notices_anything(
        tmp_path, monkeypatch, caplog, instrument, kind, mode):
    """Tests 1, 2 and 4 of the review: the default against "Off", and "Off" against what
    4.3.134 did with the option off. The filter row: not ticked, M0, the polariser, D65."""
    ti1 = _chart(tmp_path, kind)
    for row in ((None, "n", "p", "6") if mode == "manual" else (None,)):
        got = {}
        for setting in (D.CHOICE_M1_M2, D.CHOICE_OFF):
            tab = _tab(monkeypatch, setting, instrument, mode=mode, row=row, ti1=ti1, kind=kind)
            got[setting] = _what_start_does(tab, ti1, row, monkeypatch, caplog)
        off, default = got[D.CHOICE_OFF], got[D.CHOICE_M1_M2]
        # 4.3.134 with the option off
        assert off == {"note": ("", "", ""), "cancelled": False, "blocked": False,
                       "args": ("-F %s " % row if row else "") + "-T 0.7", "dual": None,
                       "folder": None, "auto": off["auto"], "said": [], "text": "",
                       "app_log": []}, (row, off)
        if row == "n" and instrument[0] == "i1Pro 2":
            # the one difference, on purpose: an i1Pro 2 refuses every -F, so "M0" in the row
            # made ArgyllCMS stop before the first strip. On an instrument KNOWN to be an
            # i1Pro 2 the row is a choice of condition, and M0 needs no -F
            assert default["args"] == "-T 0.7" or kind in ("calibration", "CR30 chart",
                                                           "i1iO table chart")
            default["args"] = off["args"]
            default["app_log"] = []
        assert default == off, row


@pytest.mark.parametrize("mode", ["guided", "manual"])
def test_the_control_always_does_say_and_do_something(tmp_path, monkeypatch, caplog, mode):
    """The table above would be empty words if the same calls never saw a dual scan."""
    ti1 = _chart(tmp_path, "profiling")
    tab = _tab(monkeypatch, D.CHOICE_ALWAYS, INSTRUMENTS[2], mode=mode, ti1=ti1)
    got = _what_start_does(tab, ti1, None, monkeypatch, caplog)
    assert got["note"][0] == "will_run" and got["dual"] and got["folder"] and got["app_log"]
    tab = _tab(monkeypatch, D.CHOICE_ALWAYS, INSTRUMENTS[1], mode=mode, ti1=ti1)
    with pytest.raises(_Asked):
        monkeypatch.setattr(tab, "_dual_ask_model",
                            lambda *a: (_ for _ in ()).throw(_Asked()))
        fam = tab._dual_model_decision(fresh=True)
        assert fam.kind == IM.ASK
        tab._dual_ask_model(None)


@pytest.mark.parametrize("mode", ["guided", "manual"])
def test_the_note_leaves_the_log_with_the_run_type_it_was_true_for(tmp_path, monkeypatch, mode):
    """"Each strip is read twice" stayed in the log box after a switch to Calibration, whose
    chart is read once. What the log said before and after it stays untouched."""
    twice = "Dual scan: each strip is read twice"
    charts = {k: _chart(tmp_path, k) for k in ("profiling", "calibration", "verification")}
    tab = _tab(monkeypatch, D.CHOICE_ALWAYS, INSTRUMENTS[2], mode=mode)
    tab._log.appendPlainText("before \U0001F600")      # two units of a text cursor, one character
    tab.set_ti1_path(charts["profiling"])
    assert tab._log.toPlainText().count(twice) == 1
    tab._log.appendPlainText("after")
    with_note = tab._log.toPlainText()
    tab.set_ti1_path(charts["calibration"])
    said = tab._log.toPlainText()
    assert twice not in said and "read twice" not in said and "M-DUAL" not in said
    assert "before \U0001F600\n" in said and "\nafter" in said
    assert len(said) < len(with_note)
    tab.set_ti1_path(charts["profiling"])
    assert tab._log.toPlainText().count(twice) == 1, "it comes back with the run type"
    tab.set_ti1_path(charts["verification"])
    assert tab._log.toPlainText().count(twice) == 1, "the other wording replaces it"


def test_the_note_of_a_started_measurement_stays_in_the_log(tmp_path, monkeypatch, caplog):
    tab = _tab(monkeypatch, D.CHOICE_ALWAYS, INSTRUMENTS[2], mode="guided",
               ti1=_chart(tmp_path, "profiling"))
    tab._log_dual_decision()                           # every START does this
    tab.set_ti1_path(_chart(tmp_path, "calibration"))
    assert "Dual scan: each strip is read twice" in tab._log.toPlainText()


def test_an_emptied_log_stays_empty(tmp_path, monkeypatch):
    tab = _tab(monkeypatch, D.CHOICE_ALWAYS, INSTRUMENTS[2], mode="guided",
               ti1=_chart(tmp_path, "profiling"))
    tab._log.clear()
    tab._dual_note_take_back()
    assert tab._log.toPlainText() == ""


@pytest.mark.parametrize("row,cond", [("5", "M1"), ("u", "M2")])
@pytest.mark.parametrize("kind", KINDS)
def test_m1_or_m2_in_manual_is_a_dual_scan_where_there_is_one(
        tmp_path, monkeypatch, caplog, kind, row, cond):
    """Every run type: profiling, refinement and verification read twice; a calibration chart
    is read with the lamp only and says nothing; another instrument's chart is untouched."""
    ti1 = _chart(tmp_path, kind)
    tab = _tab(monkeypatch, D.CHOICE_M1_M2, INSTRUMENTS[2], row=row, ti1=ti1, kind=kind)
    got = _what_start_does(tab, ti1, row, monkeypatch, caplog)
    assert got["cancelled"] is False and got["blocked"] is False
    if kind in ("calibration", "CR30 chart"):
        assert got["dual"] is None and got["note"] == ("", "", "")
        if kind == "calibration":
            assert got["args"] == "-T 0.7" and got["folder"] is None
        return
    if kind == "i1iO table chart":                 # the table's own path plans it
        assert got["dual"] is None
        return
    assert got["dual"][-2:] == ["--dual-chosen", cond] and got["args"] == "-T 0.7"
    want = ti1.parent / "conditions"
    assert Path(got["folder"]) == want
    assert got["note"][0] == ("fixed_order" if kind == "fixed order" else "will_run")
    assert got["app_log"]


# ---- independent of the i1Pro 3 option (test 5) ------------------------------------------

@pytest.mark.parametrize("keep", [True, False])
def test_the_dual_scan_does_not_ask_the_i1pro3_option(tmp_path, monkeypatch, caplog, keep):
    ti1 = _chart(tmp_path, "profiling")
    tab = _tab(monkeypatch, D.CHOICE_M1_M2, INSTRUMENTS[2], row="5", ti1=ti1,
               **{C.SETTING: keep})
    got = _what_start_does(tab, ti1, "5", monkeypatch, caplog)
    assert got["dual"] and Path(got["folder"]) == ti1.parent / "conditions"


@pytest.mark.parametrize("setting", D.CHOICES)
def test_the_i1pro3_option_does_not_ask_the_dual_scan(tmp_path, monkeypatch, setting):
    from workflow.measure_manager import MeasureParams
    ti1 = _chart(tmp_path, "profiling")
    for keep in (True, False):
        tab = _tab(monkeypatch, setting, INSTRUMENTS[4], row="5", ti1=ti1, **{C.SETTING: keep})
        p = MeasureParams(ti1_path=str(ti1))
        p.extra_args = "-F 5"
        p.engine_condition_dir = tab._condition_dir_for(p)
        tab._apply_dual_scan(p)
        assert p.extra_args == "-F 5" and p.engine_dual_args is None
        assert (p.engine_condition_dir is not None) is keep


# ---- "Build from" only where the files are; "Off" hides none (tests 3 and 6) --------------

@pytest.mark.parametrize("setting", D.CHOICES)
def test_build_from_goes_by_the_files_and_by_nothing_else(tmp_path, qtbot, setting):
    from tests.test_engine_v2_options import _tab as _profile_tab
    from tests.test_i1pro3_conditions_files import _sibling
    for keep in (False, True):
        tab = _profile_tab(tmp_path, **{D.SETTING: setting, C.SETTING: keep})
        qtbot.addWidget(tab)
        plain = _spectral_ti3(tmp_path / f"plain{keep}" / "chart.ti3")
        tab.set_ti3_path(plain, propagate=False)
        assert tab._cond_combo.isHidden(), (setting, keep)
        both = _spectral_ti3(tmp_path / f"both{keep}" / "chart.ti3")
        for cond in ("M1", "M2"):
            _sibling(both, cond)
        tab.set_ti3_path(both, propagate=False)
        assert not tab._cond_combo.isHidden(), (setting, keep)
        tab._on_build_from_chosen(tab._cond_combo.findData("M2"))
        assert tab._build_from_file() == C.condition_file(both, "M2")


def test_off_averages_the_reads_in_m1_and_m2(tmp_path):
    from types import SimpleNamespace
    from tests.test_i1pro3_conditions_averaging import _average_main, _reads
    from ui.tabs.tab_measure import TabMeasure
    run, reads = _reads(tmp_path)
    main = _average_main(run, reads)
    lines: list = []
    fake = SimpleNamespace(_settings=_Settings(**{D.SETTING: D.CHOICE_OFF}),
                           _log=SimpleNamespace(appendPlainText=lines.append))
    TabMeasure._average_the_conditions(fake, main, reads, "mean")
    assert C.condition_file(main, "M1") is not None and C.condition_file(main, "M2") is not None
    assert lines and "beta" not in " ".join(lines).lower()


def test_off_continues_a_dual_measurement_as_one_and_says_so(tmp_path, monkeypatch, caplog):
    ti1 = _chart(tmp_path, "profiling")
    main = _dual_ti3(ti1.with_suffix(".ti3"), ["A1", "B1", "C1"])
    from workflow.dual_scan import storage
    from workflow.dual_scan.scale import ScaleChoice
    std = ScaleChoice.standard()
    main.write_text(main.read_text(encoding="utf-8").replace("BEGIN_DATA_FORMAT", "\n".join((
        f'{storage.SCALE_KEYWORD} "{std.value:.4f}"',
        f'{storage.SOURCE_KEYWORD} "{std.source}"',
        f'{storage.WHITE_KEYWORD} "instrument"', "BEGIN_DATA_FORMAT")), 1), encoding="utf-8")
    assert storage.start_guard(main, True, std, "instrument") is None
    _partial_pair(main, ["A1", "B1", "C1"])
    tab = _tab(monkeypatch, D.CHOICE_OFF, INSTRUMENTS[2], ti1=ti1)
    monkeypatch.setattr(tab, "_measurement_to_continue", lambda: main)
    got = _what_start_does(tab, ti1, None, monkeypatch, caplog)
    assert got["dual"] and got["folder"] and got["blocked"] is False
    kind, title, body = got["note"]
    want = M.M_DUAL_CONTINUES_OFF.render(option=D.switch_label(), where=D.where_label(),
                                         off=D.choice_label(D.CHOICE_OFF))
    assert kind == "" and title == want[0] and body.startswith(want[1])
    assert tab._dual_continues_dual() and "for a new measurement" in tab._dual_m0_instead()
    # patch by patch no title speaks of passes per strip; a strip without M1 / M2 names it
    monkeypatch.setattr(tab, "_resolve_patch_by_patch", lambda _mode: True)
    assert tab._dual_note_now() == (kind, "Dual scan", body)
    fill = M.M_DUAL_CONTINUE_FILL_PATCH.render(strips="strip B")
    monkeypatch.setattr(tab, "_fill_note_text", lambda: fill)
    assert tab._dual_note_now() == ("", fill[0], want[1] + " " + fill[1])
    # a new measurement beside it is an ordinary one
    monkeypatch.setattr(tab, "_measurement_to_continue", lambda: None)
    assert _what_start_does(tab, ti1, None, monkeypatch, caplog)["dual"] is None


# ---- the note on a chart in fixed order -------------------------------------------------

def test_the_fixed_order_note_is_said_once_and_can_be_switched_off(tmp_path, monkeypatch):
    ti1 = _chart(tmp_path, "fixed order")
    tab = _tab(monkeypatch, D.CHOICE_ALWAYS, INSTRUMENTS[2], ti1=ti1)
    kind, title, body = tab._dual_note_now()
    assert kind == "fixed_order" and title == M.M_DUAL_FIXED_ORDER.render()[0]
    assert body.startswith(M.M_DUAL_FIXED_ORDER.render()[1])
    assert M.M_DUAL_BEFORE_START.render(use="")[1][:60] in body   # nothing is left out
    tab._settings.set("dual_scan_notes_hidden", "fixed_order")
    assert tab._dual_note_now()[0] == "will_run"
    # patch by patch there is no second pass over a strip, so no such note
    tab._settings.set("dual_scan_notes_hidden", "")
    monkeypatch.setattr(tab, "_resolve_patch_by_patch", lambda *_a: True)
    assert tab._dual_note_now()[0] == "will_run"


@pytest.mark.parametrize("setting,mode,row", [
    (D.CHOICE_M1_M2, "manual", "5"), (D.CHOICE_M1_M2, "manual", "u"),
    (D.CHOICE_ALWAYS, "manual", ""), (D.CHOICE_ALWAYS, "guided", "")])
@pytest.mark.parametrize("chart", ["profiling", "fixed order"])
def test_patch_by_patch_the_note_speaks_of_patches(tmp_path, monkeypatch, setting, mode, row, chart):
    """2026-12-29: it said "each strip is read twice, on the ruler" with "-p" ticked, where one
    press reads a patch with both lights and no ruler is used."""
    from workflow.measurement_condition import condition_name
    tab = _tab(monkeypatch, setting, INSTRUMENTS[2], mode=mode, row=row,
               ti1=_chart(tmp_path, chart))
    chosen = condition_name({"5": "M1", "u": "M2"}.get(row, "M0"))
    box = tab._pbp_cb if mode == "guided" else tab._m_pbp_cb
    box.setChecked(True)
    assert tab._dual_note_now() == ("will_run",) + tuple(
        M.M_DUAL_BEFORE_START_PATCH.render(use=D.what_it_is_for(chosen)))
    assert "strip" not in " ".join(tab._dual_note_now())
    said = []
    monkeypatch.setattr(tab._log, "appendPlainText", said.append)
    tab._spot_session = tab._is_pbp_checked()       # what START does
    tab._on_dual_session({"chosen": "M1", "scale": 1.156, "scale_source": "standard"})
    assert "Each patch is read" in said[-1] and "strip" not in said[-1]
    # why it cannot run: the way out names patches as well
    if setting == D.CHOICE_M1_M2:
        monkeypatch.setattr(tab, "_dual_highres_now", lambda: True)
        assert "each patch is read once" in tab._dual_note_now()[2]
        monkeypatch.setattr(tab, "_dual_highres_now", lambda: False)
    box.setChecked(False)
    assert "strip" in tab._dual_note_now()[2]
    tab._spot_session = tab._is_pbp_checked()
    tab._on_dual_session({"chosen": "M1", "scale": 1.156, "scale_source": "standard"})
    assert "Every strip is read twice" in said[-1]


@pytest.mark.parametrize("patches", [False, True])
@pytest.mark.parametrize("run, sentence", [
    ("profiling", "made from M1"), ("verification", "A verification is judged in the condition its "
                                                    "profile was built from."),
    ("refinement", "The profile is made from M0, because this run also uses the measurement data "
                   "from the pre-conditioning profile."),
    ("refinement, box not ticked", "made from M1"), ("calibration", None)])
def test_what_m1_is_for_is_true_for_the_run_type(tmp_path, monkeypatch, patches, run, sentence):
    """Review 5: in a verification the note and the log said that the profile is made from M1."""
    ti1 = _chart(tmp_path, run)
    tab = _tab(monkeypatch, D.CHOICE_M1_M2, INSTRUMENTS[2], mode="manual", row="5", ti1=ti1)
    tab._m_pbp_cb.setChecked(patches)
    if run == "verification":
        monkeypatch.setattr(type(tab), "_is_verification_run", lambda _s: True)
    elif run.startswith("refinement"):
        seed = ti1.parent / "preconditioning.ti3"
        seed.write_text("CTI3\n", encoding="utf-8")
        tab._precond_ti3 = seed
        tab._m_use_precond_cb.setVisible(True)
        tab._m_use_precond_cb.setChecked("not ticked" not in run)
    elif run == "calibration":
        assert "made from" not in " ".join(tab._dual_note_now() or ())
        return
    kind, _title, body = tab._dual_note_now()
    assert kind == "will_run" and sentence in body, body
    assert body.count("rofile is made") + body.count("judged") == 1
    said = []
    monkeypatch.setattr(tab._log, "appendPlainText", said.append)
    tab._spot_session = patches
    tab._on_dual_session({"chosen": "M1", "scale": 1.156, "scale_source": "standard"})
    if "made from M1" in sentence:
        assert "Build Profile is set to M1" in said[-1]
    else:
        assert sentence in said[-1] and "Build Profile" not in said[-1]


def test_choosing_m0_in_the_row_takes_the_note_away_again(tmp_path, monkeypatch):
    """Ticking the row starts at M1, so the note shows; M0, or no tick, hides it at once."""
    from ui.tabs.tab_measure import TabMeasure
    tab = _tab(monkeypatch, D.CHOICE_M1_M2, INSTRUMENTS[2],
               ti1=_chart(tmp_path, "fixed order"))
    monkeypatch.setattr(tab, "_measure_filter_code",
                        lambda *a, **k: TabMeasure._measure_filter_code(tab))
    tab._refresh_dual_note()
    line = tab._status_bar_lbl
    row = next(o for o in tab._m_chartread_opts if o.key == "filter")
    assert line.isHidden()
    row.checkbox.setChecked(True)
    for code, hidden in (("5", False), ("n", True), ("u", False), ("n", True), ("5", False)):
        row.widget.setCurrentIndex(row.widget.findData(code))
        assert line.isHidden() is hidden, code
    row.checkbox.setChecked(False)
    assert line.isHidden()


def test_import_has_no_note_about_reading(tmp_path, monkeypatch):
    """IMPORT reads nothing, so nothing is said about how strips or patches are read."""
    from ui.tabs.tab_measure import TabMeasure
    tab = _tab(monkeypatch, D.CHOICE_M1_M2, INSTRUMENTS[2],
               ti1=_chart(tmp_path, "fixed order"))
    monkeypatch.setattr(tab, "_measure_filter_code",
                        lambda *a, **k: TabMeasure._measure_filter_code(tab))
    monkeypatch.setattr(tab, "_import_available", lambda: True)
    row = next(o for o in tab._m_chartread_opts if o.key == "filter")
    row.checkbox.setChecked(True)
    row.widget.setCurrentIndex(row.widget.findData("5"))
    for mode, hidden in (("manual", False), ("import", True), ("manual", False)):
        tab._switch_mode(mode)
        assert tab._status_bar_lbl.isHidden() is hidden, mode


def test_guided_never_takes_an_m1_from_a_saved_row(tmp_path, monkeypatch):
    """GUIDED shows no such choice, so a value that reaches it asks for nothing."""
    tab = _tab(monkeypatch, D.CHOICE_M1_M2, INSTRUMENTS[2], mode="guided",
               ti1=_chart(tmp_path, "profiling"))
    monkeypatch.setattr(tab, "_measure_filter_code", lambda *a, **k: "5")
    assert not tab._dual_asked_for() and not tab._dual_concerns_now()
    assert tab._dual_note_now() == ("", "", "")
    assert not tab._dual_plan_now().dual


@pytest.mark.parametrize("row", ["5", "u"])
@pytest.mark.parametrize("name,forced", [("i1Pro2", True), ("i1Pro", False), ("i1Pro3", False)])
def test_only_a_real_dual_scan_adds_the_both_directions_flag(tmp_path, monkeypatch, name,
                                                             forced, row):
    """Second review, L2: a ColorMunki chart, M1 or M2 chosen. Only the i1Pro 2 whose dual
    scan runs gets -b from the remembered name; an i1Pro or i1Pro 3 gets what master sends."""
    ti1 = _chart(tmp_path, "profiling")
    _made_for(ti1, "X-Rite ColorMunki")
    tab = _tab(monkeypatch, D.CHOICE_M1_M2, ("x", None, name), row=row, ti1=ti1)
    tab._bidir_widgets("manual")[0].setChecked(True)
    assert (tab._bidir_auto_decision()[0] == "force") is forced
    p = tab._collect_manual()
    assert p.force_bidir is forced
    if forced:
        # another instrument reports itself: the start is repeated as on master, without -b
        tab._apply_dual_scan(p)
        assert p.engine_dual_args and tab._dual_params_for(IM.OTHER).force_bidir is False


@pytest.mark.parametrize("setting", [D.CHOICE_M1_M2, D.CHOICE_ALWAYS])
@pytest.mark.parametrize("model", ["", "i1Pro2"])
def test_a_spectroscan_owner_is_not_asked_about_an_i1pro2(tmp_path, monkeypatch, setting, model):
    """Second review, L3: a SpectroScan is on a serial port, so USB shows nothing."""
    ti1 = _chart(tmp_path, "profiling")
    _made_for(ti1, "GretagMacbeth SpectroScan")
    tab = _tab(monkeypatch, setting, ("x", None, model), row="u", ti1=ti1)
    monkeypatch.setattr(tab, "_dual_ask_model",
                        lambda *_a: (_ for _ in ()).throw(_Asked("asked")))
    assert tab._dual_question_cancelled() is False
    assert not tab._dual_plan_now().dual
    kind, title, _body = tab._dual_note_now()
    assert (kind == "cannot:other_chart") if setting == D.CHOICE_ALWAYS else title == ""
    # an i1Pro on USB is an i1Pro, whatever the chart says
    monkeypatch.setattr(IM, "attached_family", lambda: IM.FAMILY_I1PRO)
    tab._dual_usb_cache = None
    assert tab._dual_model_decision().source != "chart"


def test_the_note_follows_the_patch_by_patch_box(tmp_path, monkeypatch):
    """Second review, H1: with M0-only strips, the note names the way that works."""
    tab = _tab(monkeypatch, D.CHOICE_M1_M2, INSTRUMENTS[2], row="5",
               ti1=_chart(tmp_path, "profiling"))
    monkeypatch.setattr(tab, "_fill_main", lambda: tmp_path / "x.ti3")
    monkeypatch.setattr(tab, "_fill_strips", lambda *_a: ["B"])
    monkeypatch.setattr(tab, "_measurement_to_continue", lambda: tmp_path / "x.ti3")
    monkeypatch.setattr("workflow.dual_scan.storage.read_dual_record",
                        lambda *_a: type("R", (), {"dual": True})())
    monkeypatch.setattr(C, "no_pair_kept", lambda *_a: False)
    monkeypatch.setattr(C, "file_condition", lambda *_a: "M0")
    strip = tab._fill_note_text()
    assert "Patch-by-patch mode (-p)" in strip[1] and "takes you back" in strip[1]
    tab._refresh_dual_note()
    tab._m_pbp_cb.setChecked(True)
    patch = tab._fill_note_text()
    assert patch == M.M_DUAL_CONTINUE_FILL_PATCH.render(strips="strip B")
    assert "takes you back" not in patch[1]


# ---- the Read single patches window ------------------------------------------------------

def test_the_spot_window_offers_the_row_only_to_a_known_i1pro2(monkeypatch):
    from types import SimpleNamespace
    from ui.dialogs.spot_read_dialog import SpotReadDialog
    known = SpotReadDialog._i1pro2_dual_known

    def ask(setting, family, model="", seen=""):
        s = _Settings(**{D.SETTING: setting})
        if model:
            IM.remember_reported(s, model)
        return known(SimpleNamespace(
            _settings=s, _detected_instrument=seen,
            _i1pro2_family_known=lambda: family == IM.FAMILY_I1PRO))
    default = D.CHOICE_M1_M2
    assert ask(default, IM.FAMILY_I1PRO) is False              # an i1Pro 1 has the same id
    assert ask(default, IM.FAMILY_I1PRO, "i1Pro") is False
    assert ask(default, IM.FAMILY_I1PRO3, "i1Pro2") is False
    assert ask(default, IM.FAMILY_I1PRO, "i1Pro2") is True
    assert ask(default, IM.FAMILY_I1PRO, seen="i1Pro2") is True
    assert ask(D.CHOICE_ALWAYS, IM.FAMILY_I1PRO) is True


def test_a_continued_dual_scan_is_never_told_that_m0_alone_makes_it_one_pass(
        tmp_path, monkeypatch):
    """A measurement started as a dual scan goes on as one, whatever the row or the setting
    says: every "or measure M0 instead" then names the new measurement it takes."""
    ti1 = _chart(tmp_path, "profiling")
    tab = _tab(monkeypatch, D.CHOICE_M1_M2, INSTRUMENTS[2], row="5", ti1=ti1)
    monkeypatch.setattr(tab, "_dual_nocal_now", lambda: True)
    monkeypatch.setattr(tab, "_measurement_to_continue", lambda: None)
    assert "new measurement" not in tab._dual_m0_instead()
    assert "Or choose M0" in tab._dual_note_now()[2]
    monkeypatch.setattr(tab, "_dual_continues_dual", lambda: True)
    way = tab._dual_m0_instead()
    assert way.startswith(tab._dual_m0_way()) and "for a new measurement" in way
    kind, _title, body = tab._dual_note_now()
    assert kind == "cannot:nocal" and "Or choose M0" not in body


def test_the_tables_way_out_with_off_names_the_new_measurement():
    from ui import i1io_table_window as W
    texts = [W.reason_text(r) for r in ("dual_calibration_not_kept", "dual_no_uv_tables",
                                        "dual_calibration_failed")]
    texts.append(W.reason_text("dual_calibration_failed", {"why": "no_uv_tables"}))
    for t in texts:
        assert "“Off”" in t and "stays a dual scan when you continue it" in t, t
    # M0 in the filter row is enough unless the setting says "Always"
    assert "choose M0 in “Spectral filter type (-F)”. If the dual scan is set to “Always”" in texts[1]
