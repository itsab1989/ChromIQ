"""A drive with a simulated instrument measures a chart made for that instrument.

Three times a drive read a ColorMunki chart with a simulated i1Pro, and each time it was
noticed only afterwards. `scripts/userdrive.Drive` now ends such a drive before anything is
measured."""
from __future__ import annotations

import json
import re
import sys
import zipfile
from pathlib import Path

import pytest

pytest.importorskip("PyQt6")
from tests.test_a_driver_always_ends import (  # noqa: E402, F401 - fixtures
    _bare_drive, _quiet_loop, qapp, userdrive,
)

ROOT = Path(__file__).resolve().parents[1]
ZIP = ROOT / "scripts" / "drive_projects" / "i1Pro-Demo.zip"
sys.path.insert(0, str(ROOT / "scripts"))


@pytest.mark.parametrize("env, plays", [
    ({}, "i1pro"),
    ({"CHROMIQ_REPLAY_INSTRUMENT": "i1pro2"}, "i1pro"),
    ({"CHROMIQ_REPLAY_INSTRUMENT": "i1pro3"}, "i1pro"),
    ({"CHROMIQ_REPLAY_INSTRUMENT": "colormunki"}, "colormunki"),
    ({"CHROMIQ_REPLAY_INSTRUMENT": "dtp20"}, "dtp20"),
    ({"CHROMIQ_REPLAY_MODE": "xy"}, "spectroscan"),
    ({"CHROMIQ_REPLAY_MODE": "chart"}, "i1isis")])
def test_what_the_simulation_plays(userdrive, env, plays):
    assert userdrive.simulated_instrument(env) == plays


@pytest.mark.parametrize("name, family", [
    ("GretagMacbeth i1 Pro", "i1pro"), ("X-Rite i1 Pro 2", "i1pro"),
    ("X-Rite i1 Pro 3", "i1pro"), ("X-Rite i1iO", "i1pro"),
    ("X-Rite ColorMunki", "colormunki"), ("X-Rite DTP20", "dtp20"),
    ("GretagMacbeth SpectroScan", "spectroscan"), ("X-Rite i1iSis", "i1isis"),
    ("CR30", "cr30"), ("Konica Minolta FD-9", "konicaminoltafd-9")])
def test_the_family_of_a_chart(userdrive, name, family):
    assert userdrive.chart_family(name) == family


def _start(userdrive, qapp, tmp_path, monkeypatch, chart, plays, *, allow=False, replay=True):
    """A drive whose script starts a measurement the way the app does."""
    (tmp_path / "x.ti2").write_text(f'CTI2\nTARGET_INSTRUMENT "{chart}"\n', encoding="utf-8")
    monkeypatch.setenv("CHROMIQ_REPLAY_INSTRUMENT", plays)
    monkeypatch.delenv("CHROMIQ_REPLAY_MODE", raising=False)
    _quiet_loop(qapp)
    d = _bare_drive(userdrive, qapp, tmp_path, monkeypatch)
    d.allow_wrong_chart = allow
    started = []

    class Runner:
        def run(self, tool, args, cwd, **kw):
            started.append((tool, args, cwd, kw))
    runner = Runner()
    d._watch_the_chart(runner)
    args = ["--json"] + (["--replay", "r.txt"] if replay else []) + ["-v", "x"]

    def script(d):
        yield 0
        runner.run("/app/chromiq-chartread", args, tmp_path, use_pty=False)
        yield 50
    return d.run(script), started, "\n".join(d.notes)


def test_a_wrong_pair_ends_the_drive_before_anything_starts(userdrive, qapp, tmp_path,
                                                            monkeypatch):
    rc, started, said = _start(userdrive, qapp, tmp_path, monkeypatch, "X-Rite ColorMunki",
                               "i1pro2")
    assert rc == userdrive.RC_WRONG_CHART == 5
    assert started == []
    assert 'made for "X-Rite ColorMunki", but the simulated instrument is i1pro' in said


@pytest.mark.parametrize("chart, plays, kw", [
    ("GretagMacbeth i1 Pro", "i1pro2", {}),
    ("X-Rite ColorMunki", "colormunki", {}),
    ("X-Rite ColorMunki", "i1pro2", {"allow": True}),
    ("X-Rite ColorMunki", "i1pro2", {"replay": False})])
def test_every_other_start_goes_through_unchanged(userdrive, qapp, tmp_path, monkeypatch, chart,
                                                  plays, kw):
    rc, started, _ = _start(userdrive, qapp, tmp_path, monkeypatch, chart, plays, **kw)
    assert rc == 0
    assert [(t, c, k) for t, _a, c, k in started] == [
        ("/app/chromiq-chartread", tmp_path, {"use_pty": False})]


def test_the_ready_i1pro_project_is_what_it_says(userdrive, tmp_path, monkeypatch):
    monkeypatch.setattr(userdrive, "DEMO_PACK", tmp_path / "no pack")
    userdrive._bring_project("i1Pro-Demo", tmp_path)
    from core.file_manager import Project
    p = Project.load(tmp_path / "i1Pro-Demo")
    assert [r.id for r in p.all_runs()] == ["run1", "run2"]
    charts = sorted(str(f.relative_to(p.root)) for f in p.root.rglob("*.ti2"))
    assert charts == ["cal/i1Pro-Demo-cal.ti2", "runs/run1/i1Pro-Demo.ti2",
                      "runs/run1/verifications/i1Pro-Demo-verify.ti2",
                      "runs/run2/i1Pro-Demo.ti2"]
    for f in charts:
        name = re.search(r'TARGET_INSTRUMENT "(.*)"', (p.root / f).read_text(encoding="utf-8"))[1]
        assert userdrive.chart_family(name) == "i1pro", f
    assert (p.root / "runs/run1/i1Pro-Demo.icc").is_file()
    assert not (p.root / "runs/run2/i1Pro-Demo.ti3").exists()


def test_the_ready_project_names_nobodys_folders():
    with zipfile.ZipFile(ZIP) as z:
        for n in z.namelist():
            assert n.startswith("i1Pro-Demo/"), n
            assert b"/Users/" not in z.read(n), n
        assert json.loads(z.read("i1Pro-Demo/project.json"))["former_names"] == []
