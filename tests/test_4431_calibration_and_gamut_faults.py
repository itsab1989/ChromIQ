"""4.3.131: five small faults of the calibration modules and the gamut view.

a. Re-calibrate / Verify got ``name.cal.cal`` when the previous calibration
   came from Browse or a drop: printcal appends ``.cal`` itself.
b. The end of a printcal run was read as "exit 0 and the .cal is there": a
   passing Verify or a dry run beside an older .cal "created" a file, a Verify
   that found differences and a dry run without a .cal "failed".
c. "Show edge plot" went into a page nobody opened.
d. Apply Calibration's "Verbose" box did nothing (applycal.c asks for -v only
   in the check, which always has it) and is gone.
e. A gamut surface resolution of exactly 4 was left out as "the default",
   which is 10.

The real-ArgyllCMS half is skipped without it; every call has a timeout.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.argyll_env import suite_bin
from workflow import printcal_runner as PC
from workflow import gamut_viewer as GV
from workflow.gamut_viewer import GamutViewer, GamutViewerParams
from workflow.printcal_runner import PrintcalParams, PrintcalRunner

ROOT = Path(__file__).resolve().parents[1]
SRGB = ROOT / "assets/profiles/sRGB.icm"
PROFILE = (ROOT / "tests/data/g_basti_et8550_run1_verify"
           / "ET8550_EpsPremSG_AdobeRGB_CM_Okt26.icc")


class _Runner:
    """Stands in for ArgyllRunner: *write* is what the tool leaves on disk."""
    is_running = False

    def __init__(self, code=0, lines=(), write=None):
        self.code, self.lines, self.write = code, lines, write
        self.args: list = []
        self.prev_was_there = None

    def run(self, tool, args, cwd, on_line, on_finish):
        self.args = args
        if "-r" in args or "-e" in args:
            self.prev_was_there = (Path(cwd) / (args[-2] + ".cal")).exists()
        for ln in self.lines:
            on_line(ln)
        if self.write is not None:
            (Path(cwd) / (args[-1] + ".cal")).write_text(self.write, encoding="utf-8")
        on_finish(self.code)


@pytest.fixture
def ti3(tmp_path, monkeypatch):
    monkeypatch.setattr("workflow.cal_repair.repair_embedded_cal",
                        lambda *_a, **_k: None)
    p = tmp_path / "cal" / "Paper-cal.ti3"
    p.parent.mkdir()
    p.write_text("CTI3\n", encoding="utf-8")
    return p


def _run(ti3, fake, **kw):
    r = PrintcalRunner(fake, None)
    got: list = []
    r.run(PrintcalParams(ti3_path=ti3, **kw), lambda _l: None, got.append)
    assert len(got) == 1
    return r, got[0]


def _cal(tag: str) -> str:
    """The text of a small, sound calibration for one ink set."""
    return (f'CAL\n\nDESCRIPTOR "{tag}"\nDEVICE_CLASS "OUTPUT"\n'
            'COLOR_REP "CMY"\nBEGIN_DATA_FORMAT\nCMY_I CMY_C CMY_M CMY_Y\n'
            'END_DATA_FORMAT\nBEGIN_DATA\n0 0 0 0\n1 1 1 1\nEND_DATA\n'
            'CAL\nBEGIN_DATA_FORMAT\nPARAMTYPE\nEND_DATA_FORMAT\nBEGIN_DATA\n'
            'END_DATA\nCAL\nBEGIN_DATA_FORMAT\nCMY_I_DE CMY_C_DE CMY_M_DE '
            'CMY_Y_DE\nEND_DATA_FORMAT\nBEGIN_DATA\n0 0 0 0\n1 60 70 80\n'
            'END_DATA\n')


#: One whose curves turn light into dark.
BAD = _cal("bad").replace("0 0 0 0\n1 1 1 1\n", "0 1 1 1\n1 0 0 0\n")


# --- a ---------------------------------------------------------------------

@pytest.mark.parametrize("given,passed", [
    ("/x/old.cal", "/x/old"),
    ("/x/OLD.CAL", "/x/OLD"),
    ("/x/a folder/My Paper v1.0.cal", "/x/a folder/My Paper v1.0"),
    ("/x/v1.0", "/x/v1.0"),                  # typed without the ending
    ("/x/old.cal.cal", "/x/old.cal"),        # really called that
    ("old", "old"),
])
@pytest.mark.parametrize("mode", ["recalibrate", "verify"])
def test_the_previous_cal_goes_to_printcal_without_its_ending(
        ti3, given, passed, mode):
    _dir, args = PrintcalRunner(None, None).command_for(
        PrintcalParams(ti3_path=ti3, mode=mode, prev_cal=given))
    assert args[-2:] == [passed, "Paper-cal"]


def test_an_upper_case_ending_is_found_on_every_file_system(ti3, tmp_path):
    other = tmp_path / "other"
    other.mkdir()
    (other / "OLD.CAL").write_text(_cal("x"), encoding="utf-8")
    fake = _Runner(lines=["Verified OK"])
    _run(ti3, fake, mode="verify", prev_cal=str(other / "OLD.CAL"))
    assert fake.prev_was_there
    # a temporary copy, where one was needed, is gone again
    if Path(fake.args[-2]).parent != other:
        assert not Path(fake.args[-2]).parent.exists()


def test_the_temporary_copy_of_an_upper_case_cal(ti3, tmp_path, monkeypatch):
    """The Linux branch, on a Mac too: ``OLD.cal`` is not there there."""
    prev = tmp_path / "OLD.CAL"
    prev.write_text(_cal("x"), encoding="utf-8")
    real = Path.is_file
    monkeypatch.setattr(Path, "is_file", lambda self, **k: (
        False if self == tmp_path / "OLD.cal" else real(self, **k)))
    fake = _Runner(lines=["Verified OK"])
    _run(ti3, fake, mode="verify", prev_cal=str(prev))
    copy = Path(fake.args[-2])
    assert copy.parent != tmp_path and copy.name == "OLD"
    assert fake.prev_was_there and not copy.parent.exists()


# --- b ---------------------------------------------------------------------

@pytest.mark.parametrize("old_cal", [False, True])
@pytest.mark.parametrize("mode,dry,code,lines,write,want", [
    ("initial", False, 0, (), _cal("new"), "created"),
    ("imitation", False, 0, (), _cal("new"), "created"),
    ("recalibrate", False, 0, (), _cal("new"), "recalibrated"),
    ("initial", True, 0, (), None, "dry_run"),
    ("recalibrate", True, 0, (), None, "dry_run"),
    ("verify", False, 0, ("Verified OK",), None, "verified"),
    ("verify", False, 1, ("Verification FAILED",), None, "verify_differs"),
    ("verify", True, 1, ("Verification FAILED",), None, "verify_differs"),
    # real failures stay failures
    ("verify", False, 1, ("printcal: Error - No cal target 'x.cal' found",),
     None, None),
    ("verify", False, -9, ("Verification FAILED",), None, None),
    ("initial", False, 1, (), None, None),
    ("initial", True, 1, (), None, None),
])
def test_the_end_of_a_run_is_read_by_its_mode(ti3, old_cal, mode, dry, code,
                                              lines, write, want):
    cal = ti3.with_suffix(".cal")
    if old_cal:
        cal.write_text("old", encoding="utf-8")
    r, got = _run(ti3, _Runner(code, lines, write), mode=mode, dry_run=dry,
                  prev_cal="x")
    assert got == (cal if want is not None else None)
    assert r.outcome == want


def test_a_verification_always_prints_its_verdict():
    p = PrintcalParams(ti3_path=Path("m.ti3"), prev_cal="x", verbosity=0)
    r = PrintcalRunner(None, None)
    p.mode = "verify"
    assert "-v1" in r.command_for(p)[1]
    p.mode = "recalibrate"
    assert "-v0" in r.command_for(p)[1]


def test_a_replaced_cal_is_kept_every_time(ti3):
    """Re-calibrate writes over the .cal it read; the spec says the old one
    goes to cal/old/ (calibration_run_type.md, walk-through C, step 10)."""
    cal = ti3.with_suffix(".cal")
    cal.write_text(_cal("one"), encoding="utf-8")
    for new in (_cal("two"), _cal("three")):
        before = cal.read_text(encoding="utf-8")
        r, _got = _run(ti3, _Runner(write=new), mode="recalibrate",
                       prev_cal=str(cal))
        assert r.kept_cal.read_text(encoding="utf-8") == before
        assert r.kept_cal.parent.parent == ti3.parent / "old"
    kept = sorted(p.read_text(encoding="utf-8") for p in (ti3.parent / "old").rglob("*.cal"))
    assert kept == [_cal("one"), _cal("two")]
    assert cal.read_text(encoding="utf-8") == _cal("three")


def test_nothing_is_kept_when_nothing_was_replaced(ti3):
    r, _ = _run(ti3, _Runner(write=_cal("first")), mode="initial")
    assert r.kept_cal is None
    r, _ = _run(ti3, _Runner(), mode="initial", dry_run=True)
    assert r.kept_cal is None
    assert not (ti3.parent / "old").exists()


class _Ends:
    """printcal that does *act* to the .cal and ends with *code*."""

    is_running = False

    def __init__(self, act, code=0):
        self.act, self.code, self.saw, self.ran = act, code, None, False

    def run(self, tool, args, cwd, on_line, on_finish):
        self.ran = True
        cal = Path(cwd) / (args[-1] + ".cal")
        # what is on the disk while printcal works
        self.saw = [p.read_text(encoding="utf-8") for p in cal.parent.glob("old/*/*.cal")]
        self.act(cal)
        on_finish(self.code)


@pytest.mark.parametrize("mode", ["recalibrate", "initial", "imitation"])
def test_the_copy_is_there_before_printcal_starts(ti3, mode):
    """ChromIQ killed, or the power gone, in the middle: an old whole file
    is on the disk."""
    cal = ti3.with_suffix(".cal")
    cal.write_text(_cal("old"), encoding="utf-8")
    run = _Ends(lambda p: p.write_text(_cal("new"), encoding="utf-8"))
    r, _ = _run(ti3, run, mode=mode, prev_cal=str(cal))
    assert run.saw == [_cal("old")]
    assert r.kept_cal.read_text(encoding="utf-8") == _cal("old")


@pytest.mark.parametrize("act,code,changed", [
    (lambda p: p.write_text(_cal("new")[:90], encoding="utf-8"), 1, True),   # half a file
    (lambda p: p.write_text(_cal("new"), encoding="utf-8"), -15, True),   # cancelled at the end
    (lambda p: p.unlink(), 1, True),
    (lambda p: None, 1, False),                         # nothing done
    (lambda p: None, -15, False),                       # cancelled
    (lambda p: p.write_text(BAD, encoding="utf-8"), 0, True),             # wrong result
], ids=["half", "cancelled", "deleted", "untouched", "stopped", "wrong"])
def test_a_run_that_fails_leaves_everything_as_it_was(ti3, act, code,
                                                      changed):
    cal = ti3.with_suffix(".cal")
    cal.write_text(_cal("old"), encoding="utf-8")
    os.utime(cal, (1e9, 1e9))
    r, got = _run(ti3, _Ends(act, code), mode="recalibrate", prev_cal=str(cal))
    assert got is None and r.outcome is None and r.kept_cal is None
    assert cal.read_text(encoding="utf-8") == _cal("old") and cal.stat().st_mtime == 1e9
    assert not (ti3.parent / "old").exists()
    said = r.primary_failure()
    assert bool(said) == changed
    if said:
        assert f"still there, unchanged:\n{cal}" in said[1]


def test_an_old_folder_with_other_copies_stays(ti3):
    cal = ti3.with_suffix(".cal")
    cal.write_text(_cal("old"), encoding="utf-8")
    other = ti3.parent / "old" / "2026-01-01_000000" / "x.cal"
    other.parent.mkdir(parents=True)
    other.write_text("mine", encoding="utf-8")
    _run(ti3, _Ends(lambda p: None, 1), mode="recalibrate", prev_cal=str(cal))
    assert [p.name for p in (ti3.parent / "old").rglob("*.cal")] == ["x.cal"]


def test_no_copy_no_start(ti3):
    cal = ti3.with_suffix(".cal")
    cal.write_text(_cal("old"), encoding="utf-8")
    (ti3.parent / "old").write_text("a file in the way", encoding="utf-8")
    run = _Ends(lambda p: p.write_text(_cal("new"), encoding="utf-8"))
    r, got = _run(ti3, run, mode="recalibrate", prev_cal=str(cal))
    assert not run.ran and not r.started and got is None
    assert cal.read_text(encoding="utf-8") == _cal("old")
    assert "nothing was started" in r.primary_failure()[1]
    assert (ti3.parent / "old").read_text(encoding="utf-8") == "a file in the way"


@pytest.mark.parametrize("act,code", [
    (lambda p: p.write_text(BAD, encoding="utf-8"), 0), (lambda p: p.write_text("half", encoding="utf-8"), 1)])
def test_when_the_old_file_cannot_be_put_back(ti3, monkeypatch, act, code):
    """Full disk or open elsewhere: the copy stays, and the window says so."""
    cal = ti3.with_suffix(".cal")
    cal.write_text(_cal("old"), encoding="utf-8")

    def no(*_a, **_k):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(PC.os, "replace", no)
    monkeypatch.setattr(PC.Path, "write_bytes", no)
    r, _ = _run(ti3, _Ends(act, code), mode="recalibrate", prev_cal=str(cal))
    copy = next((ti3.parent / "old").rglob("*.cal"))
    assert copy.read_text(encoding="utf-8") == _cal("old") and r.kept_cal == copy
    text = r.primary_failure()[1]
    assert str(copy) in text and "not in its usual place" in text
    assert "unchanged" not in text and "thrown" not in text


def test_a_file_that_is_open_elsewhere_is_written_instead(ti3, monkeypatch):
    """Windows: moving over an open file fails, writing into it may not."""
    cal = ti3.with_suffix(".cal")
    cal.write_text(_cal("old"), encoding="utf-8")

    def no(*_a, **_k):
        raise PermissionError(13, "in use")
    monkeypatch.setattr(PC.os, "replace", no)
    r, _ = _run(ti3, _Ends(lambda p: p.write_text(BAD, encoding="utf-8")), mode="recalibrate",
                prev_cal=str(cal))
    assert cal.read_text(encoding="utf-8") == _cal("old")
    assert "still there, unchanged" in r.primary_failure()[1]
    assert not (ti3.parent / "old").exists()


def test_a_first_calibration_that_fails_leaves_no_file(ti3, monkeypatch):
    cal = ti3.with_suffix(".cal")
    r, _ = _run(ti3, _Ends(lambda p: p.write_text("half", encoding="utf-8"), 1), mode="initial")
    assert not cal.exists()
    assert "no calibration file here before" in r.primary_failure()[1]

    def no(*_a, **_k):
        raise PermissionError(13, "in use")
    monkeypatch.setattr(PC.Path, "unlink", no)
    r, _ = _run(ti3, _Ends(lambda p: p.write_text("half", encoding="utf-8"), 1), mode="initial")
    text = r.primary_failure()[1]
    assert cal.exists() and "could not delete" in text and str(cal) in text


@pytest.mark.parametrize("kw", [{"mode": "verify"},
                                {"mode": "recalibrate", "dry_run": True}])
def test_a_run_that_writes_nothing_makes_no_copy(ti3, kw):
    cal = ti3.with_suffix(".cal")
    cal.write_text(_cal("old"), encoding="utf-8")
    run = _Ends(lambda p: None)
    _run(ti3, run, prev_cal=str(cal), **kw)
    assert run.ran and run.saw == []


@pytest.mark.skipif(not hasattr(os, "chflags"), reason="macOS file locks")
@pytest.mark.parametrize("tries", [1, 3])
def test_a_locked_file_leaves_no_copies_behind(ti3, tries):
    """Locked in the Finder: printcal cannot write, and the lock must not
    travel to the copy, which then could not be removed."""
    import stat
    cal = ti3.with_suffix(".cal")
    cal.write_text(_cal("old"), encoding="utf-8")
    older = ti3.parent / "old" / "2026-01-01_000000" / cal.name
    older.parent.mkdir(parents=True)
    older.write_text(_cal("old"), encoding="utf-8")               # the same content, not ours
    os.chflags(cal, stat.UF_IMMUTABLE)
    try:
        for _ in range(tries):
            run = _Ends(lambda p: None, 1)
            r, _ = _run(ti3, run, mode="recalibrate", prev_cal=str(cal))
            assert len(run.saw) == 2 and r.outcome is None
        assert list((ti3.parent / "old").rglob("*.cal")) == [older]
        assert [p.name for p in (ti3.parent / "old").iterdir()] == [
            "2026-01-01_000000"]
    finally:
        os.chflags(cal, 0)
    assert cal.read_text(encoding="utf-8") == _cal("old")


def test_the_copy_stays_while_the_live_file_is_another(ti3):
    """The one guard before a copy is removed."""
    cal = ti3.with_suffix(".cal")
    cal.write_text(_cal("old"), encoding="utf-8")
    r = PrintcalRunner(None, None)
    r._out_cal = cal
    assert r._copy_the_old_cal()
    copy = r._copy
    cal.write_text(_cal("other"), encoding="utf-8")
    r._drop_the_copy()
    assert copy.read_text(encoding="utf-8") == _cal("old")
    cal.write_text(_cal("old"), encoding="utf-8")
    r._drop_the_copy()
    assert not (ti3.parent / "old").exists()


@pytest.mark.skipif(os.name == "nt", reason="links and rights")
def test_a_link_stays_a_link_and_the_rights_stay(ti3, tmp_path):
    real = tmp_path / "elsewhere.cal"
    real.write_text(_cal("old"), encoding="utf-8")
    real.chmod(0o640)
    cal = ti3.with_suffix(".cal")
    cal.symlink_to(real)
    _run(ti3, _Ends(lambda p: p.write_text(BAD, encoding="utf-8")), mode="recalibrate",
         prev_cal=str(cal))
    assert cal.is_symlink() and real.read_text(encoding="utf-8") == _cal("old")
    assert real.stat().st_mode & 0o777 == 0o640


@pytest.mark.parametrize("started,says", [
    (False, "Nothing was started. No file was changed."),
    (True, "printcal failed")])
def test_the_log_says_whether_anything_was_started(tmp_path, qtbot,
                                                   monkeypatch, started, says):
    from tests.test_the_new_profile_engine_is_one_switch import _tab
    tab = _tab(tmp_path, profile_engine_beta=False)
    qtbot.addWidget(tab)
    ti3 = tmp_path / "m.ti3"
    ti3.write_text("CTI3\n", encoding="utf-8")
    tab._cal_ti3_path = ti3
    monkeypatch.setattr(tab, "_confirm_build_from_incomplete",
                        lambda *_a, **_k: True)

    def fake_run(_params, on_line, on_finish):
        tab._printcal_runner.started = started
        on_finish(None)
    monkeypatch.setattr(tab._printcal_runner, "run", fake_run)
    tab._on_printcal_run()
    log = tab._pc_log.toPlainText()
    assert says in log
    assert ("printcal failed" in log) is started


def test_the_wrong_result_window_names_the_other_two_causes(ti3):
    r, _ = _run(ti3, _Ends(lambda p: p.write_text(BAD, encoding="utf-8")), mode="initial")
    text = r.primary_failure()[1]
    assert "when a goal of 0 % is set" in text and "Video RGB" in text


@pytest.mark.parametrize("outcome,window,writes", [
    ("created", [False], True),
    ("recalibrated", [True], True),
    ("verified", [], False),
    ("verify_differs", [], False),
    ("dry_run", [], False),
])
def test_the_tab_says_what_the_run_was(tmp_path, qtbot, monkeypatch, outcome,
                                       window, writes):
    from tests.test_the_new_profile_engine_is_one_switch import _tab
    tab = _tab(tmp_path, profile_engine_beta=False)
    qtbot.addWidget(tab)
    ti3 = tmp_path / "m.ti3"
    ti3.write_text("CTI3\n", encoding="utf-8")
    tab._cal_ti3_path = ti3
    monkeypatch.setattr(tab, "_confirm_build_from_incomplete",
                        lambda *_a, **_k: True)
    shown: list = []
    monkeypatch.setattr(
        tab, "_show_printcal_result_dialog",
        lambda _p, recalibrated=False: shown.append(recalibrated))

    def fake_run(_params, on_line, on_finish):
        tab._printcal_runner.outcome = outcome
        on_finish(tmp_path / "m.cal")

    monkeypatch.setattr(tab._printcal_runner, "run", fake_run)
    tab._ac_cal_edit.setText("")
    tab._on_printcal_run()
    log = tab._pc_log.toPlainText()
    assert "[ERROR]" not in log
    assert ("file created" in log) == (outcome == "created")
    assert ("No file was written" in log) == (not writes)
    assert shown == window
    assert bool(tab._ac_cal_edit.text()) == writes


# --- c, e ------------------------------------------------------------------

@pytest.mark.parametrize("res", [1.0, 4.0, 10.0, 20.0])
def test_the_surface_resolution_is_always_passed_on(res):
    args = GamutViewer._build_args(
        GamutViewerParams(icc_path=Path("a.icc"), sres=res), Path("a.icc"))
    assert "-d" in args and args[args.index("-d") + 1] == f"{res:.1f}"


def _page(body: str) -> str:
    return f"<html><Scene><Transform>{body}</Transform></Scene></html>"


def test_the_edge_lines_come_into_the_page_that_is_shown(tmp_path):
    page, edges = tmp_path / "a.x3d.html", tmp_path / "a_e.x3d.html"
    page.write_text(_page("<Shape>SURFACE</Shape>"), encoding="utf-8")
    line = ("<Shape>\n<IndexedLineSet coordIndex='0 1 -1'><Coordinate point="
            "'0 0 0 1 1 1'></Coordinate><Color color='1 0 0 1 0 0'></Color>"
            "</IndexedLineSet>\n</Shape>\n")
    edges.write_text(_page("<Shape><Box></Box></Shape>" + line * 12), encoding="utf-8")
    GV._add_edge_plot(page, edges)
    text = page.read_text(encoding="utf-8")
    assert text.count("<IndexedLineSet") == 12 and "SURFACE" in text
    assert "<Box" not in text              # the second page's own axes stay out
    assert "<Color" not in text            # else invisible on the surface
    assert text.endswith("</Scene></html>")


def test_a_missing_edge_page_leaves_the_shape_as_it_is(tmp_path):
    page = tmp_path / "a.x3d.html"
    page.write_text(_page("<Shape>SURFACE</Shape>"), encoding="utf-8")
    before = page.read_text(encoding="utf-8")
    GV._add_edge_plot(page, tmp_path / "none.html")
    assert page.read_text(encoding="utf-8") == before


# --- d ---------------------------------------------------------------------

def test_the_verbose_box_is_gone_and_an_old_setting_still_loads(tmp_path,
                                                               qtbot):
    from tests.test_the_new_profile_engine_is_one_switch import _tab
    tab = _tab(tmp_path, profile_engine_beta=False, applycal_verbose=True,
               applycal_mode="remove")
    qtbot.addWidget(tab)
    assert not hasattr(tab, "_ac_verbose_cb")
    assert tab._ac_mode_combo.currentData() == "remove"
    tab._on_ac_save_defaults()


# --- with real ArgyllCMS ---------------------------------------------------

def _tool(name: str) -> str:
    p = suite_bin() / name
    return str(p) if p.is_file() else (shutil.which(name) or "")


class _Real:
    is_running = False

    def run(self, tool, args, cwd, on_line, on_finish):
        p = subprocess.run([_tool(tool), *args], cwd=cwd, text=True, encoding="utf-8",
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           timeout=300)
        for ln in p.stdout.splitlines():
            on_line(ln)
        on_finish(p.returncode)


@pytest.mark.skipif(not _tool("printcal"), reason="ArgyllCMS missing")
def test_the_modes_with_real_printcal(ti3, tmp_path):
    work = ti3.parent

    def tool(name, *args):
        subprocess.run([_tool(name), *args], cwd=work, check=True,
                       capture_output=True, timeout=300)

    tool("targen", "-d2", "-s80", "-e1", "-B0", "-f0", "Paper-cal")
    tool("fakeread", str(SRGB), "Paper-cal")
    real = _Real()
    r, _ = _run(ti3, real, mode="initial", dry_run=True)
    assert r.outcome == PC.DRY_RUN and not ti3.with_suffix(".cal").exists()
    r, cal = _run(ti3, real, mode="initial")
    assert r.outcome == PC.CREATED
    other = tmp_path / "a folder"
    other.mkdir()
    prev = shutil.copy(cal, other / "My Paper v1.0.CAL")

    # the uncalibrated sheet differs; the one printed with the .cal passes
    r, _ = _run(ti3, real, mode="verify", prev_cal=str(prev), verbosity=0)
    assert r.outcome == PC.VERIFY_DIFFERS
    shutil.copy(work / "Paper-cal.ti1", work / "again.ti1")
    tool("fakeread", "-k", str(cal), str(SRGB), "again")
    r, _ = _run(work / "again.ti3", real, mode="verify", prev_cal=str(cal))
    assert r.outcome == PC.VERIFIED

    r, _ = _run(ti3, real, mode="recalibrate", prev_cal=str(cal))
    assert r.outcome == PC.RECALIBRATED and r.kept_cal.is_file()
    r, got = _run(ti3, real, mode="verify", prev_cal=str(other / "no.cal"))
    assert r.outcome is None and got is None
    assert r.primary_failure()[0] == "no_prev_cal"


@pytest.mark.skipif(not _tool("iccgamut"), reason="ArgyllCMS missing")
def test_the_edge_plot_with_real_iccgamut(tmp_path, qtbot):
    pages = {}
    for edges in (False, True):
        v = GamutViewer(_Real())
        got: list = []
        v.finished.connect(lambda _vol, html, _gam, got=got: got.append(html))
        v.run(GamutViewerParams(icc_path=PROFILE, sres=20.0, edges=edges),
              lambda _l: None, lambda _c: None)
        assert got and got[0]
        pages[edges] = Path(got[0]).read_text(encoding="utf-8")
        shutil.rmtree(Path(got[0]).parent, ignore_errors=True)
    assert "IndexedLineSet" not in pages[False]
    assert pages[True].count("<IndexedLineSet") == 12
