"""4.3.136: the chart is built from the module and the settings on screen when
Generate Chart is pressed, also when the build makes a new run.

With the calibration options on, GUIDED is not offered, but "Use as
pre-conditioning profile" opens it. Making the new run moved the bar, and the
rule that leads out of GUIDED switched to MANUAL before the settings were
read: the chart was built with MANUAL's settings and MANUAL's calibration.
"""
from __future__ import annotations

import json

import pytest

from tests.test_4436_a_rename_keeps_the_bars_chart import (  # noqa: F401
    PRJ, open_project)
from tests.test_4436_a_rename_takes_the_settings_along import (  # noqa: F401
    cal_of, told)


def on_screen(w) -> dict:
    tc = w._tab_chart
    return {"module": tc._mode_name(), "guided": tc._shared_get("guided"),
            "panel": tc._manual_layout_panel.get_recipe().to_dict(),
            "calibration": tc._manual_layout_panel.cal_settings(),
            "run type": w._target_ctl.target.run_type}


@pytest.fixture
def pressed(open_project, qapp, qtbot, monkeypatch, told):      # noqa: F811
    """Generate Chart, up to the creator: what was on screen at the press, at
    the moment the settings were read, and what they were."""
    w, root = open_project("run 3")
    tc = w._tab_chart

    def press(calibration_options, set_bound, go=None):
        qapp.processEvents()
        qtbot.waitUntil(lambda: not tc._patch_set_question_pending(),
                        timeout=60000)
        if set_bound is not None:       # None: whatever is bound by now
            tc._preset_ti1_path = (root / f"runs/run1/{PRJ}.ti1"
                                   if set_bound else None)
            tc._preset_ti1_targen_sig = None
        monkeypatch.setattr(tc, "_gate_typed_project_name",
                            lambda: (True, True))
        monkeypatch.setattr(tc, "_guided_bound_set_pages_answer",
                            lambda: "keep")
        before, read, built = on_screen(w), [], []
        real = tc._collect_params

        def collect():
            params = real()
            read.append((on_screen(w), params))
            return params
        monkeypatch.setattr(tc, "_collect_params", collect)
        for name in ("generate", "load_ti1_and_generate_preview"):
            monkeypatch.setattr(tc._creator, name,
                                lambda *a, name=name, **k: built.append(name))
        (go or tc._on_generate)()
        assert len(built) == 1, told
        assert read
        for screen, _p in read:
            assert screen == before
        return before, read[-1][1], built[0]

    def options(on):
        w._target_ctl.set_calibration_allowed(on)
        tc.set_calibration_mode(on)
    press.options, press.w, press.tc, press.root = options, w, tc, root
    return press


@pytest.mark.parametrize("set_bound", [False, True])
@pytest.mark.parametrize("run", ["", "run2"])
@pytest.mark.parametrize("kind", ["profiling", "verification"])
@pytest.mark.parametrize("left, module", [("manual", "guided"),
                                          ("guided", "manual")])
def test_the_module_on_screen_is_built(pressed, left, module, kind, run,
                                       set_bound):
    w, tc = pressed.w, pressed.tc
    pressed.options(False)
    w._target_ctl.set_run_type(kind)
    w._target_ctl.set_profile_run(run)
    tc._user_switch_mode(left)
    tc._manual_layout_panel.set_cal(str(cal_of(pressed.root, PRJ)), "apply")
    tc._user_switch_mode(module)
    if module == "guided":
        tc._shared_set("guided", "paper", "Letter")
    before, params, _how = pressed(False, set_bound)
    assert params.is_manual == (module == "manual")
    assert bool(params.engine_cal_path) == (module == "manual")
    if module == "guided":
        assert params.paper == "Letter"
    assert on_screen(w) == before
    if not run:
        assert w._target_ctl.target.profile_run == "run4"


@pytest.mark.parametrize("set_bound", [False, True])
@pytest.mark.parametrize("calibration_options", [False, True])
def test_a_refinement_is_built_from_guided(pressed, calibration_options,
                                           set_bound):
    # CHANGED FOR 4.3.138: this test held today's fault. With a set bound, the
    # refinement was expected to lay that set out again (the creator's
    # load_ti1_and_generate_preview); a refinement is made of new patches, so
    # the button lets go of the set and targen is asked in both cases.
    w, tc, root = pressed.w, pressed.tc, pressed.root
    pressed.options(calibration_options)
    w._target_ctl.set_profile_run("run1")
    tc._manual_layout_panel.set_cal(str(cal_of(root, PRJ)), "apply")
    bind(pressed, set_bound)
    tc.apply_preconditioning(next((root / "runs/run1").glob("*.icc")))
    assert tc._mode_name() == "guided"
    before, params, how = pressed(calibration_options, None)
    assert not params.is_manual and not params.engine_cal_path
    assert how == "generate"
    assert on_screen(w)["module"] == "guided"
    w._target_ctl.changed.emit()            # told again, nothing selected
    assert on_screen(w)["module"] == "guided"


def bind(pressed, on=True):
    """run1's own patch set bound, as loading one or opening its run does."""
    from PyQt6.QtWidgets import QApplication
    QApplication.processEvents()
    tc = pressed.tc
    tc._cancel_patch_set_question()
    tc._preset_ti1_path = (pressed.root / f"runs/run1/{PRJ}.ti1" if on
                           else None)
    tc._preset_ti1_targen_sig = None


LET_GO = "New patches are made for the refinement."


@pytest.mark.parametrize("module", ["guided", "manual"])
@pytest.mark.parametrize("binding", ["loaded", "built-in"])
def test_the_button_makes_new_patches_and_says_so(pressed, module, binding):
    w, tc, root = pressed.w, pressed.tc, pressed.root
    pressed.options(False)
    w._target_ctl.set_profile_run("run1")
    held = {p: p.read_bytes() for p in (root / "runs/run1").rglob("*")
            if p.is_file() and p.name != "meta.json"
            and "cache" not in p.parts}       # the tab's own notes
    bind(pressed, binding == "loaded")
    if binding == "built-in":
        from ui.tabs.tab_chart import KNUT_PRESETS
        tc._knut_active = True
        tc._knut_active_key = sorted(p.key for p in KNUT_PRESETS)[0]
        tc._knut_targen_sig = tc._targen_signature()
    assert tc._ti1_preset_active()
    tc.apply_preconditioning(next((root / "runs/run1").glob("*.icc")))
    assert not tc._ti1_preset_active() and tc._refinement_armed()
    assert tc._log.toPlainText().count(LET_GO) == 1
    if module == "manual":
        tc._user_switch_mode("manual")
    _before, params, how = pressed(False, None)
    assert how == "generate" and "-c" in params.extra_targen_args
    assert tc._log.toPlainText().count(LET_GO) == 1
    now = root / "runs/run4"
    assert list(now.glob("preconditioning.*")), "the new run was not seeded"
    assert all(p.read_bytes() == b for p, b in held.items())


def test_a_set_loaded_after_the_button_is_laid_out(pressed):
    w, tc, root = pressed.w, pressed.tc, pressed.root
    pressed.options(False)
    w._target_ctl.set_profile_run("run1")
    bind(pressed, False)
    tc.apply_preconditioning(next((root / "runs/run1").glob("*.icc")))
    assert LET_GO not in tc._log.toPlainText()
    assert pressed(False, True)[2] == "load_ti1_and_generate_preview"


@pytest.mark.parametrize("why", ["no file", "parent cannot seed", "verification"])
def test_the_set_stays_when_there_is_no_refinement(pressed, monkeypatch, why):
    w, tc, root = pressed.w, pressed.tc, pressed.root
    pressed.options(False)
    w._target_ctl.set_profile_run("run1")
    if why == "verification":
        w._target_ctl.set_run_type("verification")
    bind(pressed)
    icc = next((root / "runs/run1").glob("*.icc"))
    if why == "parent cannot seed":
        monkeypatch.setattr(tc, "_refinement_seed_problem", lambda _p: "no")
    tc.apply_preconditioning(root / "gone.icc" if why == "no file" else icc)
    assert tc._ti1_preset_active()
    assert LET_GO not in tc._log.toPlainText()


def test_the_live_preview_reads_the_module_on_screen(pressed):
    w, tc, root = pressed.w, pressed.tc, pressed.root
    pressed.options(True)
    w._target_ctl.set_profile_run("run1")
    tc._manual_layout_panel.set_cal(str(cal_of(root, PRJ)), "apply")
    w._target_ctl.set_profile_run("")
    tc._switch_mode("guided")
    ti1 = root / f"runs/run1/{PRJ}.ti1"
    _b, params, _how = pressed(True, True, lambda: tc._generate_from_ti1(
        ti1, ask=False, preview=True))
    assert not params.is_manual


def test_the_rule_still_leads_out_of_guided_afterwards(pressed):
    """GUIDED is not offered with the calibration options on (Sebastian,
    2026-08-11): the next selection in the bar leads to MANUAL as before."""
    w, tc = pressed.w, pressed.tc
    pressed.options(True)
    w._target_ctl.set_profile_run("run1")
    tc.apply_preconditioning(
        next((pressed.root / "runs/run1").glob("*.icc")))
    pressed(True, True)
    tc._generate_btn.setEnabled(True)
    w._target_ctl.set_profile_run("run2")
    assert tc._mode_name() == "manual"


def test_what_was_built_is_stored_for_the_new_run(pressed, qapp):
    """The rows of the new run's record are those on screen at the press."""
    from workflow.per_target_settings import snapshot
    w, tc = pressed.w, pressed.tc
    pressed.options(False)
    w._target_ctl.set_profile_run("")
    tc._user_switch_mode("guided")
    want = json.loads(json.dumps(snapshot(tc)))
    pressed(False, True)
    meta = json.loads((pressed.root / "runs/run4/meta.json").read_text(
        encoding="utf-8"))
    assert meta["create_chart_settings"] == want
    assert w._target_ctl.target.profile_run == "run4"
