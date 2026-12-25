"""Pages that 4.3.0 beta 4 to 4.3.127 drew for a chart file without any are
recognised when they do not match it, and nothing else is ever called wrong.

Those versions drew printtarg's standard sheet and kept it unseen. The proof is
that drawing, made once more: the pages are it, and its patches are elsewhere.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np
import pytest
import tifffile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.argyll_env import suite_bin
from workflow import old_wrong_pages as O
from workflow.chart_import import (chart_page_tiffs, draw_right_pages,
                                   rebuild_missing_pages)

_BIN = suite_bin()
_ET = Path(__file__).parent / "data" / "b1_basti_et8550_1005" / "chart.ti2"

pytestmark = pytest.mark.skipif(not (_BIN / "printtarg").exists(),
                                reason="no ArgyllCMS on this machine")


def printtarg_chart(d: Path, *options: str, n: int = 200) -> Path:
    """A chart with its own pages, printed with *options*."""
    d.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(_BIN / "targen"), "-d2", f"-f{n}", "c"], cwd=d,
                   check=True, capture_output=True, timeout=300)
    subprocess.run([str(_BIN / "printtarg"), "-pA4", "-t300", *options, "c"],
                   cwd=d, check=True, capture_output=True, timeout=300)
    return d / "c.ti2"


def old_pages(ti2: Path, *, days_ago: float = 90) -> "list[Path]":
    """What `rebuild_missing_pages` of 4.3.127 left beside *ti2*."""
    from workflow.ti2_relayout import ChartSpec, default_program, regenerate
    work = ti2.parent / "_drawn"
    spec = ChartSpec.from_ti2(ti2)
    res = regenerate(spec, default_program(spec), work, _BIN,
                     basename=ti2.stem, with_twin=False)
    many, out = len(res.tiffs) > 1, []
    for i, tif in enumerate(sorted(res.tiffs), start=1):
        dst = ti2.with_name(f"{ti2.stem}_{i:02d}.tif" if many
                            else f"{ti2.stem}.tif")
        shutil.copy2(tif, dst)
        out.append(dst)
    if not ti2.with_suffix(".ti1").exists():
        shutil.copy2(work / f"{ti2.stem}.ti1", ti2.with_suffix(".ti1"))
    shutil.rmtree(work)
    then = time.time() - days_ago * 86400
    for p in (*out, ti2.with_suffix(".ti1")):
        os.utime(p, (then, then))
    return out


def alone(ti2: Path, folder: Path, name: str = "Imported") -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    return Path(shutil.copy2(ti2, folder / f"{name}.ti2"))


def verdict(ti2: Path) -> str:
    return O.verdict(ti2, chart_page_tiffs(ti2), _BIN)


@pytest.mark.parametrize("options", [
    ("-ii1", "-a1.2"), ("-ii1", "-n"), ("-iCM", "-a0.9"), ("-iSS", "-a1.3")],
    ids=" ".join)
def test_the_old_pages_of_a_chart_made_another_way_are_wrong(options, tmp_path):
    source = printtarg_chart(tmp_path / "s", *options)
    assert verdict(source) == O.FINE               # its own pages
    ti2 = alone(source, tmp_path / "i")
    old_pages(ti2)
    assert verdict(ti2) == O.WRONG


def test_the_et8550_chart_of_the_report(tmp_path):
    ti2 = alone(_ET, tmp_path)
    old_pages(ti2)
    assert verdict(ti2) == O.WRONG


def test_a_project_renamed_since_is_recognised(tmp_path):
    """The name stands in the line along the edge, and nowhere else."""
    ti2 = alone(_ET, tmp_path)
    for page in old_pages(ti2):
        page.rename(page.with_name(page.name.replace(
            "Imported", "A much longer name of the project")))
    ti2.rename(tmp_path / "A much longer name of the project.ti2")
    assert verdict(tmp_path / "A much longer name of the project.ti2") == O.WRONG


@pytest.mark.parametrize("options", [("-ii1",), ("-ii1", "-r"), ("-iCM",),
                                     ("-ii1", "-L")], ids=" ".join)
def test_a_standard_sheet_drawn_by_the_old_versions_is_fine(options, tmp_path):
    """There the old way was right, and it stays unmentioned."""
    ti2 = alone(printtarg_chart(tmp_path / "s", *options), tmp_path / "i")
    old_pages(ti2)
    assert verdict(ti2) == O.FINE


def test_the_pages_drawn_now_are_fine(tmp_path):
    ti2 = alone(_ET, tmp_path)
    assert rebuild_missing_pages(ti2, _BIN)
    assert verdict(ti2) == O.FINE


def test_pages_somebody_changed_are_not_judged_by_their_looks(tmp_path):
    """Another picture than the old drawing is never called wrong, whatever it
    shows; the same picture saved again by another program is."""
    ti2 = alone(_ET, tmp_path)
    pages = old_pages(ti2)
    img = tifffile.imread(pages[0])
    tifffile.imwrite(pages[0], img, photometric="rgb", compression="zlib",
                     resolution=(300, 300))
    assert verdict(ti2) == O.WRONG
    changed = img.copy()
    changed[1000:1300, 500:900] = 7
    tifffile.imwrite(pages[0], changed, photometric="rgb")
    assert verdict(ti2) == O.FINE
    tifffile.imwrite(pages[0], np.rot90(img).copy(), photometric="rgb")
    assert verdict(ti2) == O.FINE


def test_one_page_missing_or_too_many_is_not_the_old_drawing(tmp_path):
    ti2 = alone(_ET, tmp_path)
    pages = old_pages(ti2)
    pages[-1].unlink()
    assert verdict(ti2) == O.FINE
    shutil.copy2(pages[0], pages[-1])
    shutil.copy2(pages[0], ti2.with_name(ti2.stem + "_09.tif"))
    assert verdict(ti2) == O.FINE


def test_without_argyllcms_nothing_is_claimed(tmp_path):
    ti2 = alone(_ET, tmp_path)
    pages = old_pages(ti2)
    assert O.verdict(ti2, pages, tmp_path / "nowhere") == O.UNKNOWN


def test_a_damaged_chart_file_is_not_judged(tmp_path):
    ti2 = alone(_ET, tmp_path)
    pages = old_pages(ti2)
    text = ti2.read_text(encoding="utf-8")
    ti2.write_text(text[:len(text) // 2], encoding="utf-8")
    assert O.verdict(ti2, pages, _BIN) == O.UNKNOWN
    pages[0].write_bytes(b"II*\0 not a picture")
    shutil.copy2(_ET, ti2)
    assert O.verdict(ti2, pages, _BIN) == O.UNKNOWN


def test_it_can_be_stopped_in_the_middle(tmp_path, monkeypatch):
    """The tool it started ends with it, and nothing stays behind."""
    ti2 = alone(_ET, tmp_path)
    pages = old_pages(ti2)
    started, scratch = [], tmp_path / "t"
    scratch.mkdir()
    real = subprocess.Popen

    def slow(cmd, **kw):
        p = real([sys.executable, "-c", "import time; time.sleep(60)"], **kw)
        started.append(p)
        return p
    monkeypatch.setattr(O.subprocess, "Popen", slow)
    monkeypatch.setattr(O.tempfile, "tempdir", str(scratch))
    stop = threading.Event()
    threading.Timer(0.4, stop.set).start()
    begun = time.monotonic()
    with pytest.raises(O.Stopped):
        O.verdict(ti2, pages, _BIN, stop)
    assert time.monotonic() - begun < 20
    assert not started or started[0].poll() is not None
    assert not list(scratch.iterdir())


def test_the_key_is_the_content_and_not_the_name(tmp_path):
    a = alone(_ET, tmp_path / "a")
    pa = old_pages(a)
    b = alone(_ET, tmp_path / "b", "Other")
    pb = [Path(shutil.copy2(p, b.with_name(p.name.replace("Imported", "Other"))))
          for p in pa]
    assert O.key_of(a, pa) == O.key_of(b, pb)
    with open(pb[0], "ab") as f:
        f.write(b"\0")
    assert O.key_of(a, pa) != O.key_of(b, pb)


# -- the right pages in their place ------------------------------------------
def files_of(folder: Path) -> dict:
    return {p.relative_to(folder).as_posix(): p.read_bytes()
            for p in folder.rglob("*") if p.is_file()}


def test_the_right_pages_take_the_place_of_the_wrong_ones(tmp_path):
    ti2 = alone(_ET, tmp_path / "run1")
    wrong = old_pages(ti2)
    ti2.with_suffix(".ti3").write_text("a measurement",
                                        encoding="utf-8")
    ti2.with_suffix(".icc").write_bytes(b"a profile")
    before = files_of(ti2.parent)
    got, folder = draw_right_pages(ti2, wrong, _BIN)
    assert got == chart_page_tiffs(ti2) and verdict(ti2) == O.FINE
    assert folder.parent == ti2.parent / "old"
    now = files_of(ti2.parent)
    for page in wrong:                     # kept, byte for byte
        assert (folder / page.name).read_bytes() == before[page.name]
    for name in ("Imported.ti1", "Imported.ti2", "Imported.ti3",
                 "Imported.icc"):
        assert now[name] == before[name]


def test_when_none_can_be_drawn_nothing_changes(tmp_path, monkeypatch):
    from workflow import chart_pages
    ti2 = alone(_ET, tmp_path / "run1")
    wrong = old_pages(ti2)
    before = files_of(ti2.parent)
    monkeypatch.setattr(chart_pages, "draw", lambda *a: None)
    assert draw_right_pages(ti2, wrong, _BIN) == ([], None)
    assert files_of(ti2.parent) == before


@pytest.mark.parametrize("step", ["a page is locked", "the disk is full",
                                  "the last rename fails"])
def test_a_failure_on_the_way_puts_everything_back(step, tmp_path, monkeypatch):
    from workflow import chart_import as CI
    ti2 = alone(_ET, tmp_path / "run1")
    wrong = old_pages(ti2)
    before = files_of(ti2.parent)
    if step == "a page is locked":
        real = CI._can_be_moved
        monkeypatch.setattr(CI, "_can_be_moved",
                            lambda p: p != wrong[-1] and real(p))
    elif step == "the disk is full":
        real2 = shutil.copy2

        def copy2(src, dst, **kw):
            if str(dst).endswith(".tif.part"):
                raise OSError(28, "No space left on device")
            return real2(src, dst, **kw)
        monkeypatch.setattr(CI.shutil, "copy2", copy2)
    else:
        real3 = Path.replace

        def replace(self, target):
            if self.name.endswith(".tif.part"):
                raise PermissionError("held")
            return real3(self, target)
        monkeypatch.setattr(Path, "replace", replace)
    with pytest.raises(OSError):
        draw_right_pages(ti2, wrong, _BIN)
    monkeypatch.undo()
    assert files_of(ti2.parent) == before


def test_a_name_held_for_a_moment_comes_back(tmp_path, monkeypatch):
    from workflow import chart_import as CI
    page = tmp_path / "x_01.tif"
    page.write_bytes(b"1")
    real, held = Path.rename, [2]

    def rename(self, target):
        if self.name.endswith(".moving") and held[0]:
            held[0] -= 1
            raise PermissionError("a scanner holds it")
        return real(self, target)
    monkeypatch.setattr(Path, "rename", rename)
    assert CI._can_be_moved(page)
    assert files_of(tmp_path) == {"x_01.tif": b"1"}


def test_a_name_that_was_not_given_back_is_when_the_chart_is_looked_up(
        tmp_path):
    """ChromIQ ended between the two renames of `_can_be_moved`."""
    from core.file_manager import Project
    from types import SimpleNamespace
    from ui.tabs.tab_chart import TabChart
    proj = Project.create_or_load(tmp_path / "P", "P")
    run = proj.current_run()
    run.chart_ti2.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(_ET, run.chart_ti2)
    stem = run.chart_ti2.stem
    (run.dir / f"{stem}_01.tif").write_bytes(b"1")
    (run.dir / f"{stem}_02.tif.moving").write_bytes(b"2")
    (run.dir / f"{stem}_01.tif.moving").write_bytes(b"older")
    target = SimpleNamespace(profile_run=run.id, is_verification=lambda: False)
    tab = SimpleNamespace(_target_ctl=SimpleNamespace(
        project_or_none=lambda: proj, target=target))
    _ti2, tiffs, _ti1 = TabChart._resolve_target_chart(tab)
    assert [t.read_bytes() for t in tiffs] == [b"1", b"2"]
    assert (run.dir / f"{stem}_01.tif.moving").read_bytes() == b"older"
