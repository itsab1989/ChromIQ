"""4.3.136: "Create the new project and delete the old one", when the chart
reads a file of the old project.

The old project went to the Trash first. Then the chart had no calibration
any more, and the window about the missing file said "Nothing was changed".
"""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from tests.test_4436_a_rename_keeps_the_bars_chart import (  # noqa: F401
    NEW, PRJ, open_project)
from tests.test_4436_a_rename_takes_the_settings_along import (  # noqa: F401
    cal_of, told, tree)


@pytest.fixture
def generate(open_project, qapp, qtbot, monkeypatch, told):     # noqa: F811
    """Generate Chart with a new name typed and "delete the old one"."""
    from core import trash
    from ui.tabs import tab_chart as T
    w, root = open_project("run 1")
    tc = w._tab_chart
    out = {"deleted": [], "built": [], "w": w, "root": root, "tc": tc,
           "said": told, "asked": [], "meanwhile": lambda: None}

    def to_trash(p):
        out["deleted"].append(Path(p))
        shutil.rmtree(p)
        return trash.TrashResult(True)
    monkeypatch.setattr(trash, "move_to_trash", to_trash)

    class Chooser:
        def __init__(self, *_a, **_k):
            out["asked"].append(1)

        def exec(self):
            out["meanwhile"]()
            return 1

        def result_action(self):
            return out.get("choice", T.TargetChangeAction.DELETE)
    monkeypatch.setattr(T, "TargetChangeDialog", Chooser)
    monkeypatch.setattr(tc, "_gate_typed_project_name", lambda: (True, True))
    for name in ("generate", "load_ti1_and_generate_preview"):
        monkeypatch.setattr(tc._creator, name,
                            lambda *a, **k: out["built"].append(a))

    def go():
        qtbot.waitUntil(lambda: not tc._patch_set_question_pending(),
                        timeout=60000)
        tc._preset_ti1_path = tc._preset_ti1_targen_sig = None    # targen
        edit = tc._active_name_field()
        blocked = edit.blockSignals(True)
        edit.setText(NEW)
        edit.blockSignals(blocked)
        tc._on_generate()
        qapp.processEvents()
        return out
    out["go"] = go
    return out


@pytest.mark.parametrize("option", ["panel", "-c", "picture", "other case",
                                    "Guided's -c"])
def test_nothing_is_deleted_while_the_chart_needs_a_file_of_it(
        generate, option):
    tc, root = generate["tc"], generate["root"]
    file = cal_of(root, PRJ)
    if option == "panel":
        tc._manual_layout_panel.set_cal(str(file), "apply")
    elif option == "other case":
        file = root.parent / root.name.upper() / "cal" / file.name
        if not file.is_file():
            pytest.skip("this volume tells upper and lower case apart")
        tc._manual_layout_panel.set_cal(str(file), "apply")
    elif option == "Guided's -c":
        file = next(root.rglob("*.icc"))
        tc._switch_mode("guided")
        tc._guided_precond_check.setChecked(True)
        tc._guided_precond_path.setText(str(file))
    elif option == "-c":
        file = next(root.rglob("*.icc"))
        pw = next(x for x in tc._manual_widgets["targen"] if x.flag == "-c")
        pw.set_value(str(file))
        pw.set_user_enabled(True)
    else:
        file = next(root.rglob("*.tif"))
        p = tc._manual_layout_panel
        p.clip_image_path.setText(str(file))
        p.clip_content_mode.setCurrentIndex(p.clip_content_mode.findData("image"))
    tc._manual_chart_notes_edit.setText("typed, not applied")
    before = tree(root)
    out = generate["go"]()
    assert out["asked"] and not out["deleted"] and not out["built"]
    assert len(out["said"]) == 1, out["said"]
    title, body = out["said"][0]
    assert title == "A file for this chart is in the old project"
    assert str(file) in body and PRJ in body
    now = {k: v for k, v in tree(root).items() if "/cache/" not in k}
    assert now == {k: v for k, v in before.items() if "/cache/" not in k}
    assert out["w"]._file_mgr.project().root == root
    assert tc._active_name_field().text() == PRJ
    assert tc._manual_chart_notes_edit.text() == "typed, not applied"
    assert tc._generate_btn.isEnabled()


def test_a_file_that_goes_missing_meanwhile_stops_the_delete_too(
        generate, tmp_path):
    cal = tmp_path / "mine.cal"
    cal.write_text("CAL", encoding="utf-8")
    generate["tc"]._manual_layout_panel.set_cal(str(cal), "apply")
    generate["meanwhile"] = cal.unlink
    out = generate["go"]()
    assert out["asked"] and not out["deleted"] and not out["built"]
    assert [t for t, _b in out["said"]] == ["A file for this chart is missing"]
    assert out["root"].is_dir()


def test_a_file_from_elsewhere_deletes_and_builds(generate, tmp_path):
    cal = tmp_path / "mine.cal"
    cal.write_bytes(cal_of(generate["root"], PRJ).read_bytes())
    generate["tc"]._manual_layout_panel.set_cal(str(cal), "apply")
    out = generate["go"]()
    assert out["deleted"] == [out["root"]] and len(out["built"]) == 1
    assert out["said"] == []


def test_keeping_the_old_project_builds_with_its_file(generate):
    from ui.dialogs.target_change_dialog import TargetChangeAction
    cal = str(cal_of(generate["root"], PRJ))
    generate["tc"]._manual_layout_panel.set_cal(cal, "apply")
    generate["choice"] = TargetChangeAction.KEEP
    out = generate["go"]()
    assert not out["deleted"] and len(out["built"]) == 1 and not out["said"]
