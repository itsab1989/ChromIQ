"""4.3.139: "Pre-conditioning profile (refinement)" ticked by hand while a patch
set is bound. Generate laid the set out and ignored the tick without a word.
Now it asks which of the two to use, once and before anything else.
"""
from __future__ import annotations

import pytest

import ui.tabs.tab_chart as TC
from tests.test_4436_a_rename_keeps_the_bars_chart import (  # noqa: F401
    PRJ, open_project)
from tests.test_4436_a_rename_takes_the_settings_along import told  # noqa: F401
from tests.test_4436_generate_builds_what_is_on_screen import (  # noqa: F401
    LET_GO, bind, pressed)

GONE = "is no longer ticked"


class _Said:
    def exec(self):
        return 0


def ready(pressed, *, run="run2", set_of="run2"):
    """Guided, *run* selected, *set_of*'s set bound, run1's profile ticked."""
    from PyQt6.QtWidgets import QApplication
    w, tc, root = pressed.w, pressed.tc, pressed.root
    pressed.options(False)
    w._target_ctl.set_profile_run(run)
    tc._user_switch_mode("guided")
    QApplication.processEvents()
    bind(pressed)
    tc._preset_ti1_path = root / f"runs/{set_of}/{PRJ}.ti1"
    icc = next((root / "runs/run1").glob("*.icc"))
    tc._guided_precond_check.setChecked(True)
    tc._use_guided_precond(icc)
    return icc


def answer(monkeypatch, tc, ans):
    asked = []

    def ask(title, body, answers):
        asked.append((title, body, answers))
        return ans
    monkeypatch.setattr(tc, "_ask_about_the_bound_set", ask)
    return asked


def files(folder):
    return {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()
            and p.name != "meta.json" and "cache" not in p.parts}


def test_new_patches_with_the_profile(pressed, monkeypatch):
    tc = pressed.tc
    icc = ready(pressed)
    asked = answer(monkeypatch, tc, "new")
    _b, params, how = pressed(False, None)
    assert how == "generate" and str(icc) in params.extra_targen_args
    assert len(asked) == 1
    assert [a for a, _t in asked[0][2]] == ["new", "new run", "keep"]
    # beside "in a new run" the first button says where, too
    assert asked[0][2][0][1] == "Make new patches in this run"
    assert "Run 2" in asked[0][1] and icc.name in asked[0][1]
    assert tc._preset_ti1_path is None
    assert tc._guided_precond_check.isChecked()
    assert tc._log.toPlainText().count(LET_GO) == 1


def test_new_patches_in_a_new_run(pressed, monkeypatch):
    tc, root = pressed.tc, pressed.root
    ready(pressed)
    held = files(root / "runs/run2")
    answer(monkeypatch, tc, "new run")
    _b, params, how = pressed(False, None)
    assert how == "generate" and "-c" in params.extra_targen_args
    assert list((root / "runs/run4").glob("preconditioning.*"))
    assert files(root / "runs/run2") == held


def test_keep_lays_the_set_out_and_unticks(pressed, monkeypatch):
    tc = pressed.tc
    ready(pressed)
    asked = answer(monkeypatch, tc, "keep")
    _b, _params, how = pressed(False, None)
    assert how == "load_ti1_and_generate_preview" and len(asked) == 1
    # "nothing was changed" must be true while the build can still fail
    assert tc._guided_precond_check.isChecked()
    tc._on_generate_finished(sorted((pressed.root / "runs/run2").glob("*.tif")))
    assert not tc._guided_precond_check.isChecked()
    assert tc._log.toPlainText().count(GONE) == 1


@pytest.mark.parametrize("end", ["refused", "no chart"])
def test_a_build_that_made_nothing_leaves_the_tick(pressed, monkeypatch, end):
    tc = pressed.tc
    ready(pressed)
    answer(monkeypatch, tc, "keep")
    monkeypatch.setattr(TC, "InfoDialog", lambda *a, **k: _Said())
    pressed(False, None)
    if end == "refused":
        tc._the_chart_build_could_not_start(OSError(1, "no"))
    else:
        tc._on_generate_finished([])
    assert tc._guided_precond_check.isChecked()
    assert GONE not in tc._log.toPlainText()
    # …and a later build of another kind is not taken for that one
    tc._on_generate_finished(sorted((pressed.root / "runs/run2").glob("*.tif")))
    assert tc._guided_precond_check.isChecked()


@pytest.mark.parametrize("which", ["knut", "tc918"])
def test_a_built_in_preset_of_manual_does_not_untick_a_refinement(pressed,
                                                                  which):
    """Guided does not use the preset chosen in Manual: targen ran with -c,
    and then the log said that it had not and the next build left it out."""
    from PyQt6.QtWidgets import QApplication
    from ui.tabs.tab_chart import KNUT_PRESETS
    w, tc, root = pressed.w, pressed.tc, pressed.root
    pressed.options(False)
    w._target_ctl.set_profile_run("run2")
    tc._user_switch_mode("manual")
    QApplication.processEvents()
    bind(pressed, False)
    if which == "knut":
        tc._knut_active = True
        tc._knut_active_key = sorted(p.key for p in KNUT_PRESETS)[0]
        tc._knut_targen_sig = tc._targen_signature()
    else:
        tc._tc918_active = True
        tc._tc918_targen_sig = tc._targen_signature()
    icc = next((root / "runs/run1").glob("*.icc"))
    tc._user_switch_mode("guided")
    QApplication.processEvents()
    tc._guided_precond_check.setChecked(True)
    tc._use_guided_precond(icc)
    for _ in range(2):
        _b, params, how = pressed(False, None)
        assert how == "generate" and str(icc) in params.extra_targen_args
        tc._on_generate_finished(
            sorted((root / "runs/run2").glob("*.tif")))
        assert tc._guided_precond_check.isChecked()
        assert GONE not in tc._log.toPlainText()
    # and the preset's own chart, made in Manual, does not untick it either:
    # Guided would still make its next patches with the profile
    tc._given_set_is_built = True
    tc._on_generate_finished(sorted((root / "runs/run2").glob("*.tif")))
    assert tc._guided_precond_check.isChecked()


def test_do_not_generate_changes_nothing(pressed, monkeypatch):
    tc, root = pressed.tc, pressed.root
    icc = ready(pressed)
    bound, before = tc._preset_ti1_path, files(root)
    answer(monkeypatch, tc, "cancel")
    monkeypatch.setattr(tc, "_gate_typed_project_name", lambda: pytest.fail(
        "another question after Do not generate"))
    tc._on_generate()
    assert files(root) == before and tc._preset_ti1_path == bound
    assert tc._guided_precond_check.isChecked()
    assert tc._guided_precond_path.text() == str(icc)


def test_a_run_that_holds_the_profile_offers_only_a_new_run(pressed,
                                                            monkeypatch):
    tc = pressed.tc
    ready(pressed, run="run1", set_of="run1")
    asked = answer(monkeypatch, tc, "cancel")
    tc._on_generate()
    assert [a for a, _t in asked[0][2]] == ["new run", "keep"]
    assert "cannot be made in Run 1" in asked[0][1]


@pytest.mark.parametrize("why", ["button", "verification", "calibration",
                                 "manual", "no set", "not ticked", "no path"])
def test_nothing_is_asked(pressed, monkeypatch, why):
    w, tc, root = pressed.w, pressed.tc, pressed.root
    icc = ready(pressed)
    asked = answer(monkeypatch, tc, "cancel")
    if why == "button":
        tc.apply_preconditioning(icc)
        tc._preset_ti1_path = root / f"runs/run2/{PRJ}.ti1"
    elif why == "verification":
        monkeypatch.setattr(tc, "_is_verification_target", lambda: True)
    elif why == "calibration":
        monkeypatch.setattr(tc, "_calibration_selected", lambda: True)
    elif why == "manual":
        monkeypatch.setattr(tc, "_current_mode", lambda: "manual")
    elif why == "no set":
        tc._preset_ti1_path = None
    elif why == "not ticked":
        tc._guided_precond_check.setChecked(False)
    else:
        tc._guided_precond_path.setText("")
    assert tc._precond_or_the_set_answer() is None and not asked


def test_a_missing_profile_keeps_the_set(pressed, monkeypatch):
    tc, root = pressed.tc, pressed.root
    ready(pressed)
    tc._guided_precond_path.setText(str(root / "gone.icc"))
    asked, said = answer(monkeypatch, tc, "new"), []
    monkeypatch.setattr(tc, "_refuse_missing_build_files",
                        lambda **k: said.append(k) or True)
    assert tc._precond_or_the_set_answer() == "cancel"
    assert said and not asked and tc._preset_ti1_path is not None


@pytest.mark.parametrize("kind", ["profiling", "verification", "calibration"])
def test_a_given_set_unticks_the_box_of_a_profiling_chart(pressed, monkeypatch,
                                                          kind):
    tc = pressed.tc
    ready(pressed)
    monkeypatch.setattr(tc, "_is_verification_target",
                        lambda: kind == "verification")
    monkeypatch.setattr(tc, "_calibration_selected",
                        lambda: kind == "calibration")
    tc._the_set_is_used_not_the_precond_profile()
    assert tc._guided_precond_check.isChecked() == (kind != "profiling")
    assert tc._log.toPlainText().count(GONE) == (kind == "profiling")
