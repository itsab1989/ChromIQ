"""4.3.134 (Sebastian, 2026-12-28): Duplicate copies every profile of the run, and the record of how
the run's profile was built, so everything that asks for "the run's profile" answers the same."""
from __future__ import annotations

import os

import pytest

from core.file_manager import Project
from workflow import i1pro3_conditions as ic
from workflow.verify_expected import profile_own_condition

RECORD = {"builder": "engine", ic.BUILT_FROM_KEY: "M1", "measurement_mode": "strip",
          "colorimetry": {"illuminant": "D50"}}


def _run(tmp_path):
    proj = Project.create(tmp_path / "P", "P")
    run = proj.current_run()
    run.measurement_ti3.write_text("x", encoding="utf-8")
    s = run.stem
    for i, n in enumerate((f"{s}.icc", f"{s}-v4.icc", "colprof-comparison.icc", "My paper, matte.icc",
                           "Scanner.ICM", "calibrated.icc", "preconditioning.icc")):
        (run.dir / n).write_bytes(b"profile %d" % i)
        os.utime(run.dir / n, (1_700_000_000 + i, 1_700_000_000 + i))
    old = run.dir / "old" / "2026-12-01_100000"
    old.mkdir(parents=True)
    (old / f"{s}.icc").write_bytes(b"earlier")
    return proj, run


def test_every_profile_of_the_run_comes_across(tmp_path):
    proj, run = _run(tmp_path)
    copy = proj.duplicate_run(run)

    def files(r):
        return {p.name: (p.read_bytes(), int(p.stat().st_mtime)) for p in r.dir.iterdir()
                if p.suffix.lower() in (".icc", ".icm")}
    assert files(copy) == files(run) and len(files(copy)) == 7
    assert not (copy.dir / "old").exists()


def test_each_profile_is_listed_once_and_the_refinements_own_under_refinement(tmp_path):
    proj, run = _run(tmp_path)
    plan = {g: [p.name for p in f] for g, f, _s in proj.duplicate_run_plan(run)}
    assert sorted(plan["profile"]) == sorted(set(plan["profile"])) and len(plan["profile"]) == 6
    assert plan["refinement"] == ["preconditioning.icc"]
    assert [g for g, *_ in proj.duplicate_run_plan(run, ("chart",))] in ([], ["chart"])


@pytest.mark.parametrize("name", ["plain", "merged", "calibrated"])
def test_the_copy_answers_with_the_same_profile_and_knows_how_it_was_built(tmp_path, name):
    proj, run = _run(tmp_path)
    if name == "merged":
        (run.dir / "merged.icc").write_bytes(b"m")
        run.record_profile_build({**RECORD, "profile": "merged.icc"})
    else:
        run.record_profile_build({**RECORD, "profile": run.profile_icc.name})
    copy = proj.duplicate_run(run)
    assert copy.built_profile_icc().name == run.built_profile_icc().name
    assert copy.built_profile_icc().read_bytes() == run.built_profile_icc().read_bytes()
    assert copy.load_meta().profile_build == run.load_meta().profile_build
    assert profile_own_condition(copy) == "M1" == profile_own_condition(run)


def test_no_record_where_the_profile_did_not_come_along(tmp_path):
    proj, run = _run(tmp_path)
    run.record_profile_build({**RECORD, "profile": run.profile_icc.name})
    assert proj.duplicate_run(run, ("chart", "measurement")).load_meta().profile_build == {}
    run.profile_icc.unlink()
    (run.dir / "calibrated.icc").unlink()
    assert proj.duplicate_run(run).load_meta().profile_build == {}


def _unreadable(monkeypatch, *names):
    """`chmod 0` says nothing to an administrator: the read itself fails here."""
    import builtins
    import shutil
    real, copy = builtins.open, shutil.copy2

    def refuse(path):
        if os.path.basename(str(path)) in names:
            raise PermissionError(13, "Permission denied", str(path))
    monkeypatch.setattr(builtins, "open", lambda f, *a, **k: (refuse(f), real(f, *a, **k))[1])
    monkeypatch.setattr(shutil, "copy2", lambda s, d, **k: (refuse(s), copy(s, d, **k))[1])


def test_an_extra_profile_that_cannot_be_read_is_left_out_and_named(tmp_path, monkeypatch):
    proj, run = _run(tmp_path)
    _unreadable(monkeypatch, "Scanner.ICM")
    left = []
    copy = proj.duplicate_run(run, left_out=left)
    assert left == ["Scanner.ICM"] and not (copy.dir / "Scanner.ICM").exists()
    assert (copy.dir / "My paper, matte.icc").is_file() and copy.profile_icc.is_file()


@pytest.mark.parametrize("name", ["P.icc", "calibrated.icc", "preconditioning.icc", "P.ti3"])
def test_the_runs_own_files_still_fail_loudly(tmp_path, monkeypatch, name):
    proj, run = _run(tmp_path)
    _unreadable(monkeypatch, name)
    with pytest.raises(PermissionError):
        proj.duplicate_run(run, left_out=[])
    monkeypatch.undo()
    assert [r.id for r in Project.load(run.dir.parent.parent).all_runs()] == [run.id]


def test_a_full_disk_is_not_taken_for_an_unreadable_profile(tmp_path, monkeypatch):
    import shutil
    proj, run = _run(tmp_path)
    copy = shutil.copy2

    def full(s, d, **k):
        if os.path.basename(str(s)) == "Scanner.ICM":
            raise OSError(28, "No space left on device")
        return copy(s, d, **k)
    monkeypatch.setattr(shutil, "copy2", full)
    with pytest.raises(OSError):
        proj.duplicate_run(run, left_out=[])


def test_the_refinement_profile_in_capitals(tmp_path):
    proj, run = _run(tmp_path)
    (run.dir / "preconditioning.icc").unlink()
    (run.dir / "PRECONDITIONING.ICC").write_bytes(b"x")
    plan = {g: [p.name for p in f] for g, f, _s in proj.duplicate_run_plan(run)}
    assert plan["refinement"] == ["PRECONDITIONING.ICC"] and "PRECONDITIONING.ICC" not in plan["profile"]
    assert "PRECONDITIONING.ICC" in {p.name for p in proj.duplicate_run(run).dir.iterdir()}


@pytest.mark.parametrize("names", [[], ["Scanner.ICM", "b.icc"]])
def test_the_window_names_what_is_missing(monkeypatch, names):
    from types import SimpleNamespace

    from ui import measurement_target_bar as B
    said = []
    monkeypatch.setattr(B, "warn", lambda _p, title, text: said.append((title, text)))
    B.MeasurementTargetBar._say_what_the_copy_lacks(
        SimpleNamespace(_ctl=SimpleNamespace(duplicate_left_out=names)))
    assert len(said) == bool(names)
    if names:
        assert all(f"•  {n}" in said[0][1] for n in names)
