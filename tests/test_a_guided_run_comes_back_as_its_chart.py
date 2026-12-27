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

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests._cal_target_fixture import show_run                 # noqa: E402
from tests.test_a_redraw_is_judged_by_its_sheet import _guided  # noqa: E402
from tests.test_i1io_run_types import (_generate, _pick, _prof,  # noqa: E402,F401
                                       requires_argyll, win)

pytestmark = requires_argyll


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
    path = run.dir / "meta.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["create_chart_ui"].update(ui)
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


@pytest.mark.parametrize("instrument, before", [("CM", "i1"), ("i1", "CM"),
                                                ("i1", "i1")])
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
    {"margin_top": 50.0, "use_instrument_margins": False},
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
    opened = default_recipe("i1", "A4").to_dict()
    chart = {**opened, "layout_mode": "patch_first", "margin_top": 10.0}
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
    assert not never_chosen(None, chart, [opened], [])
    assert not never_chosen(dict(chart), chart, [opened], [])
    assert same_layout({**chart, "seed": 5}, chart, by_itself=False)


def test_the_runs_own_refinement_profile_is_known_after_a_move():
    from workflow.guided_panel import rows_manual_took
    from workflow.layout_engine.presets import default_recipe
    own = rows_manual_took(default_recipe("i1", "A4"), "/new/P/runs/run4")
    assert own["targen-c"]("/new/P/runs/run4/preconditioning.icc")
    assert own["targen-c"]("/old/P/runs/run4/preconditioning.icc")
    assert not own["targen-c"]("/new/P/runs/run3/preconditioning.icc")
    assert not own["targen-c"]("/elsewhere/mine.icc")
    assert not own["targen-c"]("")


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
