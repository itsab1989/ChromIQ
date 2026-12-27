"""4.3.132: a run made in Guided comes back as its chart.

Guided's build filed Manual's layout panel into the run although nobody had
chosen it (often another instrument's). After a run change the chart was painted
over it, the write kept the stored panel as "the run's own", and the next return
to Create Chart put that on screen, with the red line. per_target_settings.md
§2.2 (the chart wins), §4c D-4 (a default is not an answer).
"""
import json
import os
import shutil
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests._cal_target_fixture import show_run                 # noqa: E402
from tests.test_a_redraw_is_judged_by_its_sheet import _guided  # noqa: E402
from tests.test_i1io_run_types import (_generate, _pick, _prof,  # noqa: E402,F401
                                       requires_argyll, win)

pytestmark = requires_argyll

PROFILE = (Path(__file__).parent / "data/g_basti_et8550_run1_verify"
           / "ET8550_EpsPremSG_AdobeRGB_CM_Okt26.icc")


def _pump(qapp, qtbot, ms=300):
    qtbot.wait(ms)
    qapp.processEvents()


def _line(w, qtbot) -> bool:
    """The red line, once targen has said how many patches there are."""
    tc = w._tab_chart
    qtbot.waitUntil(lambda: not tc._chart_build_in_flight(), timeout=60_000)
    tc._refresh_unapplied_warning()
    return not tc._unapplied_lbl.isHidden()


def _screen(tc):
    r = tc._manual_layout_panel.get_recipe()
    return (r.instrument, r.layout_mode, r.margin_top,
            tc._chart_settings_fingerprint(), tc._unapplied_lbl.isHidden())


def _print_chart_and_back(w, qapp, qtbot):
    w._tabs.setCurrentWidget(w._tab_print)
    _pump(qapp, qtbot)
    w._tabs.setCurrentWidget(w._tab_chart)
    _pump(qapp, qtbot)


def _go(w, qapp, qtbot, run):
    """Choose *run* in the bar. (Not `show_run`: it announces the change a
    second time, which a click does not, and that takes a new baseline.)"""
    from core.measurement_target import RUN_TYPE_PROFILING
    w._target_ctl.about_to_change_target.emit()   # the pulldown is opened
    w._target_ctl.set_run_type(RUN_TYPE_PROFILING)
    w._target_ctl.set_profile_run(run.id)
    _pump(qapp, qtbot)


def _stays(w, qapp, qtbot):
    tc = w._tab_chart
    assert not _line(w, qtbot), "red line before anything was changed"
    shown = _screen(tc)
    for _ in range(2):
        _print_chart_and_back(w, qapp, qtbot)
        assert not _line(w, qtbot)
        assert _screen(tc) == shown
    return shown


def _ui(run):
    return json.loads((run.dir / "meta.json").read_text(
        encoding="utf-8"))["create_chart_ui"]


def _put(run, **ui):
    """Write *ui* into the run as 4.3.131 did, which knows no mark."""
    path = run.dir / "meta.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["create_chart_ui"].update(ui)
    doc["create_chart_ui"].pop("manual_panel", None)
    path.write_text(json.dumps(doc), encoding="utf-8")


def _two_runs(w, qapp, qtbot, instrument, before):
    """Run 1 made in Guided while Manual stood on *before*; run 2 empty."""
    tc = w._tab_chart
    first = w._file_mgr.project().current_run()
    _pick(tc, qapp, before)
    panel = _screen(tc), tc._manual_layout_panel.get_recipe().to_dict()
    _guided(tc, qapp, instrument, "A4")
    _generate(w, qapp, qtbot, expect=_prof(w))
    return tc, first, w._file_mgr.project().new_run(), panel[1]


@pytest.mark.parametrize("other_has_a_chart", [False, True])
@pytest.mark.parametrize("instrument, before", [("CM", "i1"), ("i1", "CM"),
                                                ("i1", "i1")])
def test_nothing_moves(win, qapp, qtbot, instrument, before,  # noqa: F811
                       other_has_a_chart):
    tc, first, other, _panel = _two_runs(win, qapp, qtbot, instrument, before)
    made = _screen(tc)
    _print_chart_and_back(win, qapp, qtbot)
    assert _screen(tc)[3:] == made[3:]          # quiet right after the build
    _go(win, qapp, qtbot, other)
    if other_has_a_chart:       # the store moves on before that chart is gone
        _guided(tc, qapp, "CM" if instrument == "i1" else "i1", "A4")
        _generate(win, qapp, qtbot, expect=other.dir / f"{other.stem}.ti2")
        _print_chart_and_back(win, qapp, qtbot)
    _go(win, qapp, qtbot, first)
    assert _stays(win, qapp, qtbot)[:2] == (instrument, "patch_first")
    assert _ui(first)["engine_recipe"]["instrument"] == instrument


def test_manual_opened_once_changes_nothing(win, qapp, qtbot):  # noqa: F811
    tc, first, other, _panel = _two_runs(win, qapp, qtbot, "i1", "CM")
    tc._switch_mode("manual")
    _pump(qapp, qtbot)
    _go(win, qapp, qtbot, other)
    _go(win, qapp, qtbot, first)
    _stays(win, qapp, qtbot)


@pytest.mark.parametrize("instrument, before", [("CM", "i1"), ("i1", "CM")])
def test_a_run_an_older_version_saved_is_recognised(
        win, qapp, qtbot, instrument, before):  # noqa: F811
    tc, first, other, panel = _two_runs(win, qapp, qtbot, instrument, before)
    _go(win, qapp, qtbot, other)
    _put(first, engine_recipe=panel, mode="guided")     # as 4.3.131 wrote it
    tc._written_cache().clear()
    _go(win, qapp, qtbot, first)
    assert _stays(win, qapp, qtbot)[0] == instrument
    assert _ui(first)["engine_recipe"]["layout_mode"] == "patch_first"


@pytest.mark.parametrize("own", [
    {}, {"margin_top": 50.0, "use_instrument_margins": False},
    {"offset_x_mm": 3.0}, {"chart_text": "mine"}, {"strip_pattern": "0-9"},
    {"layout_explicit": True}])
def test_what_a_person_typed_in_manual_is_kept_and_said(
        win, qapp, qtbot, own):  # noqa: F811
    tc, first, other, panel = _two_runs(win, qapp, qtbot, "i1", "i1")
    _go(win, qapp, qtbot, other)
    _put(first, engine_recipe={**panel, **own}, mode="guided")
    tc._written_cache().clear()
    _go(win, qapp, qtbot, first)
    _print_chart_and_back(win, qapp, qtbot)
    held = _ui(first)["engine_recipe"]
    assert {k: held[k] for k in own} == own
    assert held["layout_mode"] == panel["layout_mode"]
    assert _line(win, qtbot)


@pytest.mark.parametrize("mode", ["guided", "manual"])
def test_a_change_not_generated_still_shows_the_line(
        win, qapp, qtbot, mode):  # noqa: F811
    tc, first, other, _panel = _two_runs(win, qapp, qtbot, "i1", "CM")
    if mode == "manual":
        tc._switch_mode("manual")
    _go(win, qapp, qtbot, other)
    _go(win, qapp, qtbot, first)
    tc._switch_mode("manual")
    _pump(qapp, qtbot)
    tc._manual_layout_panel.margins["t"].setValue(41.0)
    _pump(qapp, qtbot)
    assert _line(win, qtbot)
    _print_chart_and_back(win, qapp, qtbot)
    assert _line(win, qtbot)
    assert _ui(first)["engine_recipe"]["margin_top"] == 41.0


@pytest.mark.parametrize("mode", ["guided", "manual"])
def test_generate_makes_the_same_chart_after_a_visit(
        win, qapp, qtbot, mode):  # noqa: F811
    tc, first, other, _panel = _two_runs(win, qapp, qtbot, "i1", "CM")
    if mode == "manual":
        show_run(win, qapp, first.id)
        tc._switch_mode("manual")
        _generate(win, qapp, qtbot, expect=first.chart_ti2)
    chart = first.chart_ti2
    side = chart.with_suffix(".channels.json")

    def record():
        doc = json.loads(side.read_text(encoding="utf-8"))
        lay = doc["layout"]
        return ({k: v for k, v in lay["recipe"].items()
                 if not k.startswith("seed")},
                [{k: v for k, v in p.items() if k in ("x", "y", "w", "h")}
                 for p in lay["patches"]], doc["auto_patches"],
                doc["create_chart_settings"]["targen-f"])
    before = record()
    kept = side.with_suffix(".was")
    shutil.copy(side, kept)
    _go(win, qapp, qtbot, other)
    _go(win, qapp, qtbot, first)
    _print_chart_and_back(win, qapp, qtbot)
    tc._switch_mode(mode)
    _generate(win, qapp, qtbot, expect=chart)
    assert side.read_bytes() != kept.read_bytes()       # it did build again
    assert record() == before


def test_a_calibration_leaves_the_runs_auto_patch_count_on(
        win, qapp, qtbot):  # noqa: F811
    from core.measurement_target import (RUN_TYPE_CALIBRATION,
                                         RUN_TYPE_PROFILING)
    tc, first, _other, _panel = _two_runs(win, qapp, qtbot, "CM", "i1")
    assert tc._manual_auto_patches_check.isChecked()
    win._settings.set("calibration_mode", True)
    win._apply_calibration_mode()
    ctl = win._target_ctl
    for kind in (RUN_TYPE_CALIBRATION, RUN_TYPE_PROFILING):
        ctl.about_to_change_target.emit()
        ctl.set_run_type(kind)
        _pump(qapp, qtbot)
    assert _ui(first)["auto"] == {"patches": True}
    assert tc._manual_auto_patches_check.isChecked()
    _stays(win, qapp, qtbot)


def test_the_openings_and_the_marks():
    """The pure half: what can only be a leftover, and what cannot."""
    from workflow.guided_panel import never_chosen, same_layout
    from workflow.layout_engine.presets import default_recipe
    opened = default_recipe("CM", "A4").to_dict()
    chart = {**default_recipe("i1", "A4").to_dict(), "margin_top": 10.0}
    other = {**opened, "patch_w_mm": 9.5, "layout_mode": "patch_first"}
    assert never_chosen(opened, chart, [opened], [])
    # "Use instrument margins" fills the boxes by itself...
    assert never_chosen({**opened, "use_instrument_margins": True,
                         "margin_top": 38.0}, chart, [opened], [])
    # ...a mark of a person's hand, or one other value, is a choice
    assert not never_chosen({**opened, "margins_explicit": True}, chart,
                            [opened], [])
    assert not never_chosen({**opened, "patch_w_mm": 9.5}, chart, [opened], [])
    # another chart's layout came with "New run", nobody made it for this one
    assert never_chosen({**other, "layout_explicit": True}, chart,
                        [opened], [other])
    # ON THE CHART'S OWN INSTRUMENT NOTHING IS GUESSED
    typed = {**chart, "margin_top": 30.0}
    assert not never_chosen(typed, chart, [typed], [typed])
    assert not never_chosen(None, chart, [opened], [])
    assert same_layout({**chart, "seed": 5}, chart, by_itself=False)


@pytest.mark.parametrize("visited", [False, True])
@pytest.mark.parametrize("what", ["pages", "paper", "instrument"])
def test_a_change_in_guided_shows_the_line_and_taking_it_back_hides_it(
        win, qapp, qtbot, what, visited):  # noqa: F811
    tc, first, other, _panel = _two_runs(win, qapp, qtbot, "i1", "CM")
    if visited:
        _go(win, qapp, qtbot, other)
        _go(win, qapp, qtbot, first)
    tc._switch_mode("guided")
    _pump(qapp, qtbot)
    assert tc._unapplied_lbl.isHidden()

    def put(new):
        if what == "pages":
            was = tc._pages_spin.value()
            tc._pages_spin.setValue(new or 4)
        else:
            box = {"paper": tc._paper_combo, "instrument": tc._instr_combo}[what]
            was = box.currentIndex()
            box.setCurrentIndex(new if new is not None else
                                (was + 1 if what == "paper"
                                 else box.findData("CM")))
        _pump(qapp, qtbot, 600)
        return was
    was = put(None)
    assert not tc._unapplied_lbl.isHidden()
    _print_chart_and_back(win, qapp, qtbot)
    assert not tc._unapplied_lbl.isHidden()
    if what == "pages":
        tc._switch_mode("manual")
        tc._switch_mode("guided")
        assert not tc._unapplied_lbl.isHidden()     # opening Manual builds nothing
    if what != "instrument":        # (an instrument brings its own page count)
        put(was)
        assert tc._unapplied_lbl.isHidden()


# -- the independent review of 27 December: a value is never lost -----------

def _c_row(tc):
    return next(p for p in tc._manual_widgets["targen"] if p.flag == "-c")


def _made_margin(run) -> float:
    return json.loads(run.chart_ti2.with_suffix(".channels.json").read_text(
        encoding="utf-8"))["layout"]["recipe"]["margin_top"]


@pytest.mark.parametrize("reopened", [False, True])
def test_a_margin_equal_to_another_charts_is_kept_and_built(
        win, qapp, qtbot, reopened):  # noqa: F811
    tc = win._tab_chart
    first = win._file_mgr.project().current_run()
    _guided(tc, qapp, "i1", "A4")
    _generate(win, qapp, qtbot, expect=first.chart_ti2)
    other = win._file_mgr.project().new_run()
    _go(win, qapp, qtbot, other)
    tc._switch_mode("manual")
    # as "New run" copies the run it starts from
    from workflow.layout_engine.presets import LayoutRecipe
    tc._set_engine_recipe(LayoutRecipe.from_dict(
        {**_ui(first)["engine_recipe"], "margin_top": 30.0}))
    _pump(qapp, qtbot)
    _generate(win, qapp, qtbot, expect=other.chart_ti2)
    assert _made_margin(other) == 30.0
    _go(win, qapp, qtbot, first)
    tc._switch_mode("manual")
    tc._manual_layout_panel.margins["t"].setValue(30.0)
    _pump(qapp, qtbot)
    tc._switch_mode("guided")
    _print_chart_and_back(win, qapp, qtbot)
    if reopened:
        tc._written_cache().clear()
        _go(win, qapp, qtbot, other)
        _go(win, qapp, qtbot, first)
        _print_chart_and_back(win, qapp, qtbot)
    assert _line(win, qtbot)
    assert _ui(first)["engine_recipe"]["margin_top"] == 30.0
    tc._switch_mode("manual")
    _pump(qapp, qtbot)
    assert tc._manual_layout_panel.margins["t"].value() == 30.0
    _generate(win, qapp, qtbot, expect=first.chart_ti2)
    assert _made_margin(first) == 30.0


@pytest.mark.parametrize("what", ["untick", "own profile", "nothing"])
def test_the_refinement_profile_of_a_revisited_run(
        win, qapp, qtbot, what):  # noqa: F811
    tc = win._tab_chart
    first = win._file_mgr.project().current_run()
    seeded = first.preconditioning_icc
    shutil.copy(PROFILE, seeded)
    _guided(tc, qapp, "i1", "A4")
    if what != "own profile":
        tc._guided_precond_check.setChecked(True)
        tc._use_guided_precond(seeded)
    _generate(win, qapp, qtbot, expect=first.chart_ti2)
    first = win._file_mgr.project().current_run()
    other = win._file_mgr.project().new_run()
    tc._switch_mode("manual")
    _pump(qapp, qtbot)
    row = _c_row(tc)
    if what == "untick":
        assert row.is_enabled_by_user
        row.set_user_enabled(False)
    elif what == "own profile":     # even the file a refinement would seed
        row.set_value(str(seeded))
        row.set_user_enabled(True)
    want = (row.get_raw_value(), row.is_enabled_by_user)
    _pump(qapp, qtbot)
    assert _line(win, qtbot) is (what != "nothing")
    _go(win, qapp, qtbot, other)
    _go(win, qapp, qtbot, first)
    _print_chart_and_back(win, qapp, qtbot)
    assert (row.get_raw_value(), row.is_enabled_by_user) == want
    assert _line(win, qtbot) is (what != "nothing")


def test_a_margin_typed_in_from_profile_gamut_is_kept(
        win, qapp, qtbot):  # noqa: F811
    """On a verification, where that module is offered."""
    from core.measurement_target import (RUN_TYPE_PROFILING,
                                         RUN_TYPE_VERIFICATION)
    tc, first, _other, _panel = _two_runs(win, qapp, qtbot, "i1", "CM")
    ctl = win._target_ctl

    def kind(k):
        ctl.about_to_change_target.emit()
        ctl.set_run_type(k)
        _pump(qapp, qtbot, 500)
    shutil.copy(PROFILE, first.dir / f"{first.stem}.icc")
    _go(win, qapp, qtbot, first)
    kind(RUN_TYPE_VERIFICATION)
    _guided(tc, qapp, "i1", "A4")
    verify = first.verifications_dir / f"{first.stem}-verify.ti2"
    _generate(win, qapp, qtbot, expect=verify)
    _pump(qapp, qtbot, 500)
    tc._switch_mode("gamut")
    _pump(qapp, qtbot)
    tc._manual_layout_panel.margins["t"].setValue(47.0)
    _pump(qapp, qtbot)
    tc._switch_mode("guided")
    kind(RUN_TYPE_PROFILING)
    kind(RUN_TYPE_VERIFICATION)
    _print_chart_and_back(win, qapp, qtbot)
    assert tc._manual_layout_panel.margins["t"].value() == 47.0
    tc._refresh_unapplied_warning()
    assert not tc._unapplied_lbl.isHidden()


@pytest.mark.parametrize("manual_first", [False, True])
def test_clearing_the_fixed_seed_shows_the_line(
        win, qapp, qtbot, manual_first):  # noqa: F811
    tc, first, other, _panel = _two_runs(win, qapp, qtbot, "i1", "i1")
    if manual_first:
        tc._switch_mode("manual")
        _pump(qapp, qtbot)
    _go(win, qapp, qtbot, other)
    _go(win, qapp, qtbot, first)
    tc._switch_mode("manual")
    _pump(qapp, qtbot)
    box = tc._manual_layout_panel.fixed_seed_cb
    assert box.isChecked() and tc._unapplied_lbl.isHidden()
    box.setChecked(False)
    _pump(qapp, qtbot)
    assert not tc._unapplied_lbl.isHidden()
    _print_chart_and_back(win, qapp, qtbot)
    assert _line(win, qtbot) and not box.isChecked()
    _go(win, qapp, qtbot, other)
    _go(win, qapp, qtbot, first)
    _print_chart_and_back(win, qapp, qtbot)
    assert _line(win, qtbot) and not box.isChecked()


def test_the_mark(win, qapp, qtbot):  # noqa: F811
    """What it says, and that a marked run is never guessed about."""
    tc, first, other, panel = _two_runs(win, qapp, qtbot, "i1", "CM")
    assert _ui(first)["manual_panel"] == {"of": "chart"}
    tc._switch_mode("manual")
    tc.save_target_settings()
    mark = _ui(first)["manual_panel"]
    assert mark["of"] == "person" and mark["seed_left_open"] is True
    ui = {**_ui(first), "engine_recipe": panel, "mode": "guided"}
    assert tc._with_the_guided_charts_layout(ui, first) is ui
    ui.pop("manual_panel")
    assert tc._with_the_guided_charts_layout(
        ui, first)["engine_recipe"]["instrument"] == "i1"


@pytest.mark.parametrize("marked", [True, False])
def test_looking_at_a_run_does_not_rewrite_its_record(
        win, qapp, qtbot, marked):  # noqa: F811
    """The mark alone is no reason to write: with it, or saved without it by
    an older version, the record stays byte for byte."""
    tc, first, other, _panel = _two_runs(win, qapp, qtbot, "i1", "CM")
    _go(win, qapp, qtbot, other)
    _go(win, qapp, qtbot, first)
    _print_chart_and_back(win, qapp, qtbot)
    _go(win, qapp, qtbot, other)
    if not marked:
        _put(first)
    path = first.dir / "meta.json"
    before = path.read_bytes()
    tc._written_cache().clear()
    for _ in range(2):
        _go(win, qapp, qtbot, first)
        _print_chart_and_back(win, qapp, qtbot)
        _go(win, qapp, qtbot, other)
    assert path.read_bytes() == before


@pytest.mark.parametrize("where", ["runs/run1/verifications", "cal"])
@pytest.mark.parametrize("instrument", ["CM", "i1"])
def test_an_old_leftover_of_a_verification_or_calibration(
        win, qapp, qtbot, where, instrument):  # noqa: F811
    """Recognised for another instrument, never for the chart's own."""
    tc, first, _other, _panel = _two_runs(win, qapp, qtbot, "i1", "CM")
    _go(win, qapp, qtbot, first)
    doc = json.loads(first.chart_ti2.with_suffix(".channels.json").read_text(
        encoding="utf-8"))
    layout = doc["layout"]
    layout["recipe"].update(instrument=instrument, margin_top=21.0)
    layout.pop("margins_chosen_by_user")
    folder = Path(win._file_mgr.project().root) / where
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "x.channels.json").write_text(json.dumps(doc), encoding="utf-8")
    ui = {**_ui(first), "engine_recipe": layout["recipe"], "mode": "guided"}
    ui.pop("manual_panel")
    out = tc._with_the_guided_charts_layout(ui, first)
    assert (out is not ui) is (instrument == "CM")


def test_a_damaged_record_is_no_recipe():
    """Values of the wrong kind: None, never an error (the reader goes through
    `recipe_as_printed` and `LayoutRecipe.from_stored`)."""
    from workflow.guided_panel import recipe_of_the_chart
    from workflow.layout_engine.presets import LayoutRecipe
    good = LayoutRecipe(instrument="i1", paper="A4").to_dict()
    six = {f"margin_{s}": 6.0 for s in ("top", "right", "bottom", "left")}
    assert recipe_of_the_chart(
        {"recipe": good, "margins_chosen_by_user": False}) is not None
    for wrong in ({**six, "border": "wide"}, {"dpi": "many"},
                  {**six, "border": [1]}):
        assert recipe_of_the_chart({"recipe": {**good, **wrong},
                                    "margins_chosen_by_user": False}) is None


def _limits_row_moves(win, qapp):  # noqa: F811
    """Preferences closes with every Instrument Limits row 3 mm larger on top,
    through the main window's own steps around it."""
    from core.settings import serialize_margin_thresholds
    tc = win._tab_chart
    before = tc.instrument_row_before_preferences()
    table = win._settings.get_margin_thresholds()

    def add(node):
        for key, value in node.items():
            if isinstance(value, dict):
                add(value)
            elif key == "T" and isinstance(value, (int, float)):
                node[key] = value + 3
    add(table)
    win._settings.set("margin_thresholds", serialize_margin_thresholds(table))
    assert tc.instrument_row_before_preferences() != before
    tc.refill_instrument_margins_after_preferences(before)
    qapp.processEvents()


def _save_defaults(win, qapp):  # noqa: F811
    win._tab_chart._on_save_defaults()
    qapp.processEvents()


@pytest.mark.parametrize("what", ["save", "limits", "both"])
@pytest.mark.parametrize("before", ["CM", "i1"])
@pytest.mark.parametrize("kind", ["profiling", "refinement", "verification"])
def test_what_moves_the_panel_by_itself_is_nobodys_choice(
        win, qapp, qtbot, tmp_path, kind, before, what):  # noqa: F811
    """"Save as Defaults" in Guided, or a changed Instrument Limits row, with
    Manual never opened: the panel is still nobody's."""
    from core.measurement_target import (RUN_TYPE_PROFILING,
                                         RUN_TYPE_VERIFICATION)
    ctl = win._target_ctl

    def go_type(k):
        ctl.about_to_change_target.emit()
        ctl.set_run_type(k)
        _pump(qapp, qtbot, 500)
    if kind == "verification":
        tc, first, other, _p = _two_runs(win, qapp, qtbot, "i1", "CM")
        shutil.copy(PROFILE, first.dir / f"{first.stem}.icc")
        _go(win, qapp, qtbot, first)
        go_type(RUN_TYPE_VERIFICATION)
        _pick(tc, qapp, before)
        _guided(tc, qapp, "i1", "A4")
        _generate(win, qapp, qtbot, expect=first.verifications_dir
                  / f"{first.stem}-verify.ti2")
        _pump(qapp, qtbot, 500)
    else:
        tc = win._tab_chart
        if kind == "refinement":
            icc = tmp_path / "refine.icc"
            shutil.copy(PROFILE, icc)
            tc._guided_precond_path.setText(str(icc))
            tc._guided_precond_check.setChecked(True)
        tc, first, other, _p = _two_runs(win, qapp, qtbot, "i1", before)
    um = tc._manual_layout_panel.use_instr_margins
    if not um.isChecked():              # on by default; nobody's choice here
        um.setChecked(True)
        tc._panel_at_the_build = tc._panel_now()
    stood = tc._panel_now()
    if what != "limits":
        _save_defaults(win, qapp)
    if what != "save":
        _limits_row_moves(win, qapp)
        assert tc._panel_now() != stood     # it did move
    assert tc._manual_waits_for_guideds_chart()
    if kind == "verification":
        go_type(RUN_TYPE_PROFILING)
        go_type(RUN_TYPE_VERIFICATION)
    else:
        _go(win, qapp, qtbot, other)
        _go(win, qapp, qtbot, first)
        assert _ui(first)["manual_panel"]["of"] == "chart"
    assert _stays(win, qapp, qtbot)[0] == "i1"


@pytest.mark.parametrize("what", ["save", "limits"])
def test_a_persons_panel_stays_a_persons(
        win, qapp, qtbot, what):  # noqa: F811
    """One number typed before either of the two: the value is kept."""
    tc, first, other, _panel = _two_runs(win, qapp, qtbot, "i1", "i1")
    um = tc._manual_layout_panel.use_instr_margins
    um.setChecked(what == "limits")
    if what == "save":
        tc._manual_layout_panel.margins["t"].setValue(47.0)
        _save_defaults(win, qapp)
    else:
        _limits_row_moves(win, qapp)
        um.setChecked(False)
        tc._manual_layout_panel.margins["t"].setValue(47.0)
        _pump(qapp, qtbot)
        _save_defaults(win, qapp)
    assert not tc._manual_waits_for_guideds_chart()
    _go(win, qapp, qtbot, other)
    _go(win, qapp, qtbot, first)
    _print_chart_and_back(win, qapp, qtbot)
    assert tc._manual_layout_panel.margins["t"].value() == 47.0
    assert _line(win, qtbot)


def test_a_paper_chosen_in_guided_and_saved_is_not_taken_for_the_charts(
        win, qapp, qtbot):  # noqa: F811
    """The save brings Guided's new paper into Manual's panel: a choice."""
    tc, first, other, _panel = _two_runs(win, qapp, qtbot, "i1", "i1")
    tc._paper_combo.setCurrentIndex(tc._paper_combo.findData("Letter"))
    tc._paper_combo.activated.emit(tc._paper_combo.currentIndex())
    _pump(qapp, qtbot)
    _save_defaults(win, qapp)
    assert not tc._manual_waits_for_guideds_chart()
    _go(win, qapp, qtbot, other)
    _go(win, qapp, qtbot, first)
    _print_chart_and_back(win, qapp, qtbot)
    assert tc._manual_layout_panel.get_recipe().paper == "Letter"
    assert tc._paper_combo.currentData() == "Letter"
    assert _line(win, qtbot)
