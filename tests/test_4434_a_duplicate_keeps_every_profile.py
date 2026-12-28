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
