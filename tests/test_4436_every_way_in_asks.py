"""4.3.136: every way in that makes a chart asks for the files its options name
before anything is moved, and also sees a file the build itself moves away."""
from __future__ import annotations

from pathlib import Path

import pytest

from tests.test_4436_a_rename_keeps_the_bars_chart import (  # noqa: F401
    NEW, PRJ, open_project, rename)
from tests.test_4436_a_rename_takes_the_settings_along import (  # noqa: F401
    cal_of, told, tree)


def files(root: Path) -> dict:
    return {k: v for k, v in tree(root).items()
            if "/cache/" not in k and not k.startswith("cache/")
            and not k.endswith(("meta.json", "project.json"))}


@pytest.fixture
def way(open_project, qtbot, monkeypatch, told):               # noqa: F811
    """A tab whose builds and questions are noted, not carried out."""
    out = {"built": [], "asked": [], "said": told}

    def go(target="run 1", engine=True):
        w, root = open_project(target, "manual", engine)
        tc = w._tab_chart
        qtbot.waitUntil(lambda: not tc._patch_set_question_pending(),
                        timeout=60000)
        monkeypatch.setattr(tc, "_gate_typed_project_name", lambda: (
            out["asked"].append("name"), (True, True))[1])
        for name in ("generate", "load_ti1_and_generate_preview"):
            monkeypatch.setattr(tc._creator, name,
                                lambda *a, **k: out["built"].append(a))
        out.update(w=w, tc=tc, root=root)
        return tc, root
    out["go"] = go
    return out


# -- a file that is not there: one test for each way in -------------------

def test_a_patch_set_that_is_laid_out(way):
    tc, root = way["go"]()
    gone = str(root.parent / "gone.cal")
    tc._manual_layout_panel.set_cal(gone, "apply")
    before = files(root)
    assert tc._generate_from_ti1(root / f"runs/run1/{PRJ}.ti1") is False
    assert not way["built"] and not way["asked"] and files(root) == before
    assert len(way["said"]) == 1 and gone in way["said"][0][1]


def test_generate_chart_asks_no_other_question_first(way):
    tc, root = way["go"]()
    gone = str(root.parent / "gone.cal")
    tc._manual_layout_panel.set_cal(gone, "apply")
    tc._on_generate()
    assert not way["built"] and not way["asked"]
    assert len(way["said"]) == 1 and gone in way["said"][0][1]


@pytest.fixture
def load(way, monkeypatch, tmp_path):
    """The button "Load patch set", with a file from elsewhere."""
    import shutil

    from ui.tabs import tab_chart as T

    def go(answer, before=lambda tc: None, **k):
        tc, root = way["go"](**k)
        src = tmp_path / "Other.ti1"
        shutil.copy(root / f"runs/run1/{PRJ}.ti1", src)
        monkeypatch.setattr(T, "open_file_dialog", lambda *_a, **_k: str(src))
        monkeypatch.setattr(tc, "_ti1_load_destination", lambda _s: (
            way["asked"].append("where"), answer)[1])
        before(tc)
        bound, there = tc._preset_ti1_path, files(root)
        tc._on_load_ti1()
        assert files(root) == there
        return tc, root, bound
    return go


def test_a_patch_set_that_is_loaded(way, load, tmp_path):
    gone = str(tmp_path / "gone.cal")
    tc, _root, bound = load(
        "into", lambda tc: tc._manual_layout_panel.set_cal(gone, "apply"))
    assert not way["built"] and not way["asked"]
    assert len(way["said"]) == 1 and gone in way["said"][0][1]
    assert tc._preset_ti1_path == bound


def test_the_settings_a_loaded_patch_set_brings(
        way, load, tmp_path, monkeypatch):
    from ui.tabs import tab_chart as T
    gone = str(tmp_path / "gone.cal")

    def sidecar(tc):
        monkeypatch.setattr(T, "ti1_sidecar", lambda _p: tmp_path / "x.json")
        monkeypatch.setattr(
            tc, "_apply_loaded_chart_settings",
            lambda _s: tc._manual_layout_panel.set_cal(gone, "apply"))
        monkeypatch.setattr(tc, "_confirm_displacing_results", lambda: True)
    tc, _root, _bound = load("into_chart", sidecar)
    assert way["asked"] == ["where"] and not way["built"]
    assert len(way["said"]) == 1 and gone in way["said"][0][1]
    assert tc._preset_ti1_path != tmp_path / "Other.ti1", "not bound"


# -- a file the build itself moves away -----------------------------------

TITLE = "This chart replaces a file it needs"


@pytest.mark.parametrize("engine", [True, False])
def test_a_calibration_chart_with_the_projects_own_calibration(way, engine):
    """It went to cal/old/ first, and the pages could then not be drawn."""
    tc, root = way["go"]("calibration", engine)
    cal = str(cal_of(root, PRJ))
    if engine:
        tc._manual_layout_panel.set_cal(cal, "apply")
    else:
        tc._manual_cal_k_pw.set_value(cal)
        tc._manual_cal_k_pw.set_user_enabled(True)
    before = files(root)
    tc._on_generate()
    assert not way["built"] and files(root) == before
    assert len(way["said"]) == 1
    assert way["said"][0][0] == TITLE and cal in way["said"][0][1]
    assert tc._generate_btn.isEnabled()


def test_a_calibration_from_elsewhere_is_used(way, tmp_path):
    tc, root = way["go"]("calibration")
    other = tmp_path / "other.cal"
    other.write_bytes(cal_of(root, PRJ).read_bytes())
    tc._manual_layout_panel.set_cal(str(other), "apply")
    tc._on_generate()
    assert way["built"] and not way["said"]


def test_a_profiling_chart_uses_the_projects_calibration(way):
    tc, root = way["go"]("run 1")
    tc._manual_layout_panel.set_cal(str(cal_of(root, PRJ)), "apply")
    tc._on_generate()
    assert way["built"] and not way["said"]


@pytest.mark.parametrize("target, moved", [("run 1", True), ("run 2", False),
                                           ("new run", False)])
def test_the_profile_of_the_run_that_is_overwritten(way, target, moved):
    """targen's -c with run 1's profile: gone to old/ when run 1 is made
    again, there when another run is."""
    tc, root = way["go"](target)
    icc = root / f"runs/run1/{PRJ}.icc"
    assert icc.is_file(), "test setup"
    pw = next(x for x in tc._manual_widgets["targen"] if x.flag == "-c")
    pw.set_value(str(icc))
    pw.set_user_enabled(True)
    tc._preset_ti1_path = tc._preset_ti1_targen_sig = None
    tc._on_generate()
    assert bool(way["built"]) is not moved
    assert [t for t, _b in way["said"]] == ([TITLE] if moved else [])


def test_a_project_that_is_emptied_first(way):
    """"Replace it" moves everything of the project to its old folder."""
    tc, root = way["go"]("run 1")
    tc._manual_layout_panel.set_cal(str(cal_of(root, PRJ)), "apply")
    tc._pending_replace = (root, PRJ)
    before = files(root)
    assert tc._refuse_missing_build_files()
    assert way["said"][0][0] == TITLE and files(root) == before
    tc._pending_replace = None
    assert not tc._refuse_missing_build_files()


def test_asked_before_the_project_is_renamed(way, monkeypatch):
    from ui.tabs import tab_chart as T
    tc, root = way["go"]("calibration")
    tc._manual_layout_panel.set_cal(str(cal_of(root, PRJ)), "apply")
    monkeypatch.setattr(T, "TargetChangeDialog", type("D", (), {
        "__init__": lambda *_a, **_k: None, "exec": lambda _s: 1,
        "result_action": lambda _s: T.TargetChangeAction.RENAME}))
    assert tc._handle_target_rename(NEW, building=True) is False
    assert root.is_dir() and not (root.parent / NEW).exists()
    assert [t for t, _b in way["said"]] == [TITLE]


# -- what a rename keeps ---------------------------------------------------

def test_the_bound_patch_set_and_the_signatures_follow(way, monkeypatch):
    tc, root = way["go"]("run 1")
    tc._manual_layout_panel.set_cal(str(cal_of(root, PRJ)), "apply")
    pw = next(x for x in tc._manual_widgets["targen"] if x.flag == "-c")
    pw.set_value(str(root / f"runs/run1/{PRJ}.icc"))
    pw.set_user_enabled(True)
    tc._preset_ti1_path = root / f"runs/run1/{PRJ}.ti1"
    sigs = {"_preset_ti1_targen_sig": tc._targen_signature,
            "_prebuilt_printtarg_sig": tc._printtarg_signature,
            "_last_auto_sig": tc._layout_signature,
            "_applied_sig": tc._chart_settings_fingerprint}
    for a, sig in sigs.items():
        setattr(tc, a, sig())
    now = rename(way["w"], monkeypatch, root)
    assert tc._preset_ti1_path == now / f"runs/run1/{NEW}.ti1"
    for a, sig in sigs.items():
        assert getattr(tc, a) == sig(), a


def test_the_run_a_new_run_starts_from_follows(way, monkeypatch):
    tc, root = way["go"]("new run")
    seed = tc._new_run_seed_dir
    assert seed is not None and root in seed.parents, "test setup"
    now = rename(way["w"], monkeypatch, root)
    assert tc._new_run_seed_dir == now / seed.relative_to(root)


def test_a_rename_loads_no_settings(way, monkeypatch):
    """Each of the two places that load them, on its own."""
    tc, _root = way["go"]("run 1")
    w, loaded = way["w"], []
    monkeypatch.setattr(tc, "load_target_settings",
                        lambda *_a, **_k: loaded.append("chart tab"))
    w._target_ctl.renamed = ("old", "new")
    try:
        tc._on_target_changed()
        assert loaded == []
        w._tabs.setCurrentWidget(tc)
        loaded.clear()
        w._load_settings_of_visible_tab()
        assert loaded == []
    finally:
        w._target_ctl.renamed = None
    tc._on_target_changed()
    w._load_settings_of_visible_tab()
    assert len(loaded) == 2, "test setup"


def test_the_device_link_window_takes_no_profile_for_a_new_run(way):
    from ui.dialogs.devicelink_dialog import DeviceLinkDialog
    way["go"]("new run")
    w = way["w"]
    # the project's current run has a profile; the bar does not name it
    w._file_mgr.project().set_current_run("run1")
    dlg = DeviceLinkDialog(w._runner, w._settings, w)
    assert dlg._dst_path is None
    dlg.deleteLater()


def test_the_last_line_only_when_the_project_was_being_renamed(way, monkeypatch):
    from workflow.measurement_messages import (
        CHART_REPLACES_TYPE_THE_NAME_AGAIN as AGAIN)
    tc, root = way["go"]("calibration")
    tc._manual_layout_panel.set_cal(str(cal_of(root, PRJ)), "apply")
    tc._refuse_files_the_build_moves()
    tc._refuse_files_the_build_moves(root=root)
    assert [b.endswith(AGAIN) for _t, b in way["said"]] == [False, True]
