"""Install Profile of the black and white mode (4.3.139): the profile sends a
printer the same greys as a corrected copy does, it goes through the one door
of all Install buttons under a name nobody takes for a colour profile, and
ChromIQ never takes it for the run's profile.

Every reading and every project is invented.
"""
from __future__ import annotations

import io
import os
import shutil
import struct
import sys
from datetime import datetime

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest
from PIL import Image, ImageCms

from tests.test_bw_mode_picture_window import (app, make, picture,  # noqa: F401
                                               root, settings, window)
from tests.test_bw_mode_profile_page import beta, run, tab  # noqa: F401
from ui import bw_icc, bw_profile, install_profile
from workflow.bw_mode import export, pictures, profile
from workflow.bw_mode.correction import Correction, Greys, lab_to_xyz
from workflow.bw_mode.support import srgb_profile

WHEN = datetime(2026, 12, 30, 12)
G = np.array([round(i * 255 / 50) for i in range(51)])
X = G / 255
RAMP = np.repeat(np.arange(256)[:, None], 3, 1)
#: The largest and the mean difference to the corrected copy, in L*, that the
#: study allowed (littleCMS with 8 bits: up to 0.60 and 0.14).
MOST, MEAN = 1.0, .2


def _made(L, a=0., b=0.) -> Greys:
    lab = np.stack([L, np.broadcast_to(a, 51), np.broadcast_to(b, 51)], -1)
    return Greys(G, lab_to_xyz(lab), np.full(51, 3))


def _matte() -> Greys:
    L = 18 + 76 * X ** 1.2
    L[:4] = L[4] + np.array([1.6, 1.2, .8, .4])     # black turns back
    return _made(L)


PRINTERS = {
    "glossy": lambda: _made(6 + 89 * X ** 1.4),
    "matte": _matte,
    "weak": lambda: _made(27 + 66 * X ** 1.5),
    "sepia": lambda: _made(14 + 80 * X ** 1.2, 9 * np.sin(np.pi * X),
                           22 * np.sin(np.pi * X) + 3 * X)}
RIGHT = (("relative", True), ("perceptual", False), ("perceptual", True))


def _lcms(icc: bytes, numbers, intent: str, bpc: bool):
    t = ImageCms.buildTransform(
        io.BytesIO(srgb_profile()), io.BytesIO(icc), "RGB", "RGB",
        renderingIntent={"perceptual": 0, "relative": 1}[intent],
        flags=ImageCms.Flags.BLACKPOINTCOMPENSATION if bpc
        else ImageCms.Flags.NONE)
    im = Image.fromarray(np.asarray(numbers, np.uint8)[None])
    return np.asarray(ImageCms.applyTransform(im, t))[0].astype(float) / 255


def _off(r: Greys, c: Correction, sent, wanted):
    """How far the print of *sent* is from that of *wanted*, in L*. Below the
    darkest grey in use the paper is what was read there."""
    def paper(m):
        return np.where(m < c.first - .3 / 255,
                        np.interp(m, r.greys / 255, r.L), c.printed_l(m))
    return np.abs(paper(sent) - paper(wanted))


@pytest.mark.parametrize("name", PRINTERS)
@pytest.mark.parametrize("intent, bpc", RIGHT)
def test_the_same_greys_as_the_corrected_copy(name, intent, bpc):
    r = PRINTERS[name]()
    c = Correction(r)
    sent = _lcms(export.rgb_icc_bytes(r, c, "x", WHEN), RAMP, intent, bpc)
    assert np.ptp(sent, axis=1).max() == 0, "not a pure grey"
    off = _off(r, c, sent[:, 0], c.lut[RAMP[:, 0] * 257] / 65535)
    assert off.max() <= MOST and off.mean() <= MEAN, (off.max(), off.mean())
    assert sent[-1, 0] == 1


def test_without_black_point_compensation_the_shadows_are_not_the_same():
    """Why the texts ask for it."""
    r = PRINTERS["weak"]()
    c = Correction(r)
    sent = _lcms(export.rgb_icc_bytes(r, c, "x", WHEN), RAMP, "relative", False)
    assert _off(r, c, sent[:, 0], c.lut[RAMP[:, 0] * 257] / 65535).max() > 5


def test_a_colour_comes_out_as_in_the_copy():
    r = PRINTERS["glossy"]()
    c = Correction(r)
    a = np.array([[i, j, k] for i in range(0, 256, 51)
                  for j in range(0, 256, 51) for k in range(0, 256, 51)])
    grey = pictures._convert(
        np.ascontiguousarray((a * 257).astype(np.uint16)[None]),
        srgb_profile(), "RGB", lambda: False)[0]
    sent = _lcms(export.rgb_icc_bytes(r, c, "x", WHEN), a, "relative", True)
    assert np.ptp(sent, axis=1).max() == 0
    off = _off(r, c, sent[:, 0], c.lut[grey] / 65535)
    assert off.max() <= MOST and off.mean() <= MEAN, (off.max(), off.mean())


@pytest.mark.skipif(sys.platform != "darwin", reason="ColorSync is of macOS")
@pytest.mark.parametrize("name", ["glossy", "matte"])
def test_colorsync_takes_it_and_sends_the_same(name):
    """Pure black too: with the first number in the curves, ColorSync sent 0
    for it, and on a matte paper 0 prints lighter."""
    import ctypes
    objc = pytest.importorskip("objc")
    from Foundation import NSBundle, NSData
    where = "/System/Library/Frameworks/ColorSync.framework"
    ns: dict = {}
    lib = NSBundle.bundleWithPath_(where)
    objc.loadBundleFunctions(lib, ns, [
        ("ColorSyncProfileCreate", b"@@o^@"),
        ("ColorSyncProfileVerify", b"B@o^@o^@"),
        ("ColorSyncTransformCreate", b"@@@")])
    names = {k: "kColorSync" + k for k in (
        "Profile", "RenderingIntent", "TransformTag", "TransformDeviceToPCS",
        "TransformPCSToDevice", "BlackPointCompensation",
        "RenderingIntentPerceptual", "RenderingIntentRelative")}
    objc.loadBundleVariables(lib, ns, [(v, b"@") for v in names.values()])
    k = {short: ns[v] for short, v in names.items()}
    convert = ctypes.CDLL(where + "/ColorSync").ColorSyncTransformConvert
    P, S, I, U = (ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int,
                  ctypes.c_uint32)
    convert.restype = ctypes.c_bool
    convert.argtypes = [P, S, S, P, I, U, S, P, I, U, S, P]

    def of(b):
        p = ns["ColorSyncProfileCreate"](
            NSData.dataWithBytes_length_(b, len(b)), None)
        return p[0] if isinstance(p, tuple) else p

    r = PRINTERS[name]()
    c = Correction(r)
    icc = export.rgb_icc_bytes(r, c, "Büttenpapier", WHEN)
    ok = ns["ColorSyncProfileVerify"](of(icc), None, None)
    assert ok[0] if isinstance(ok, tuple) else ok
    for intent, bpc in RIGHT:
        steps = [{k["Profile"]: of(b), k["TransformTag"]: k[tag],
                  k["RenderingIntent"]: k["RenderingIntent"
                                          + intent.capitalize()],
                  k["BlackPointCompensation"]: bpc}
                 for b, tag in ((srgb_profile(), "TransformDeviceToPCS"),
                                (icc, "TransformPCSToDevice"))]
        t = ns["ColorSyncTransformCreate"](steps, None)
        out = (ctypes.c_char * (256 * 6))()
        assert convert(objc.pyobjc_id(t), 256, 1, out, 3, 0, 1536,
                       (RAMP * 257).astype("<u2").tobytes(), 3, 0, 1536, None)
        sent = np.frombuffer(bytes(out), "<u2").reshape(256, 3) / 65535
        assert np.ptp(sent, axis=1).max() == 0
        off = _off(r, c, sent[:, 0], c.lut[RAMP[:, 0] * 257] / 65535)
        assert off.max() <= MOST and off.mean() <= MEAN, (intent, bpc)


# ------------------------------------------------------------ the file
def _tags(icc: bytes) -> dict:
    n = struct.unpack(">I", icc[128:132])[0]
    out = {}
    for i in range(n):
        name, at, size = struct.unpack(">4sII", icc[132 + 12 * i:144 + 12 * i])
        out[name] = icc[at:at + size]
    return out


def test_what_kind_of_profile_it_is_and_what_it_is_called(tmp_path):
    bw = profile.load(make(tmp_path, "P", 3, paper="Büttenpapier",
                           tone="Dark").parent)
    icc = export.rgb_icc_bytes(bw.greys, bw.correction,
                               export.installed_name(bw), WHEN)
    assert (icc[12:16], icc[16:20], icc[20:24], icc[36:40]) == (
        b"prtr", b"RGB ", b"Lab ", b"acsp")
    assert struct.unpack(">I", icc[:4])[0] == len(icc) < 100_000
    said = "Black and white only - P - {} - Dark"
    desc = _tags(icc)[b"desc"]
    assert said.format("Buettenpapier").encode() + b"\0" in desc
    assert said.format("Büttenpapier").encode("utf-16-be") in desc
    assert bw.path.read_bytes()[16:20] == b"GRAY"    # the run's own stays


def test_a_long_name_keeps_its_beginning_and_the_tone(tmp_path):
    bw = profile.load(make(tmp_path, "Exhibition-prints-for-the-spring-2027",
                           3, tone="Dark",
                           paper="Hahnemühle Photo Rag Baryta 315 g").parent)
    name = export.installed_name(bw)
    assert name.startswith(export.NAME + " - Exhibition") and len(name) <= 80
    assert name.endswith(" - Dark") and "Hahnem" in name
    from workflow.profile_builder import sanitise_install_stem
    assert sanitise_install_stem(name) == name      # name inside = file name
    assert export.name_inside("Mine") == "Black and white only - Mine"
    assert export.name_inside("black and white only 2") == (
        "black and white only 2")


def _name(run="run1", project="Paper", **settings) -> str:
    from pathlib import Path
    from types import SimpleNamespace
    name = export.installed_name(SimpleNamespace(
        path=Path("/x") / project / "runs" / run / "greyscale.icc",
        settings=settings, record={}))
    from workflow.profile_builder import sanitise_install_stem
    assert len(name) <= 80 and name.startswith(export.NAME)
    assert len(sanitise_install_stem(name + ".icc").encode()) < 250
    return name


def test_two_profiles_of_a_project_never_share_a_name():
    paper = "Hahnemühle Photo Rag Baryta 315 g "
    names = [_name(run, paper=paper + end, quality=q, tone="Dark",
                   colour_tone="Neutral")
             for run in ("run1", "run2", "run12")
             for end in ("glossy", "satin") for q in ("Fine", "Finest")]
    assert len(set(names)) == len(names)
    # nothing but the run differs, and the run is never shortened
    assert _name() == "Black and white only - Paper"
    assert _name("run2") == "Black and white only - Paper - Run 2"
    full = dict.fromkeys(("paper", "quality", "tone", "colour_tone"), "Ä" * 60)
    assert " - Run 12 - " in _name("run12", "L" * 200, **full)


def test_odd_input_leaves_no_trace_in_the_name():
    assert _name(paper="-----", tone=" - " * 20, colour_tone="...") == _name()
    assert _name(paper="a\x00b\x07c\nd") == "Black and white only - Paper - a b c d"
    assert _name(paper="…" * 90 + "x")                      # it ends


@pytest.fixture
def bw(run):  # noqa: F811
    from workflow.bw_mode.correction import Reading
    ti3 = run.measurement_ti3
    return profile.make(Reading.of_files(ti3, run.chart_ti2), run.dir,
                        measurement=ti3, settings={"paper": "Rag"},
                        project="Paper")


def test_the_run_keeps_it_and_never_takes_it_for_its_profile(bw):
    from core import run_delete
    from core.file_manager import Project, peek_project
    from core.measurement_target import MeasurementTarget
    p = Project.load(bw.path.parents[2])
    run = p.current_run()
    kept = run.greyscale_print_icc
    assert kept.is_file() and kept in run.greyscale_files
    # spaces: a project can never be called so, whatever somebody types
    from core.file_manager import FileManager
    assert FileManager._sanitise(kept.stem) != kept.stem
    assert not run.built_profile_icc().exists()
    assert not any(r.profile for r in peek_project(p.root).runs)
    copy = p.duplicate_run(run)
    copy = copy[0] if isinstance(copy, tuple) else copy
    plan = run_delete.plan_for(p, MeasurementTarget(profile_run=run.id))
    assert plan.bw_profile == "greyscale.icc" and not plan.has_profile
    assert copy.greyscale_print_icc.is_file()
    run.reset_chart_artefacts()
    assert not kept.exists()
    assert list((run.dir / "old").rglob(kept.name)), "it was deleted"


# ------------------------------------------------- a project "Greyscale"
RGB = bytes(16) + b"RGB " + bytes(200)          # as far as ChromIQ looks


def _project(root, name, black_and_white=True):
    from core.file_manager import Project
    from tests.test_bw_mode_correction import chart
    from workflow.bw_mode.correction import Reading
    p = Project.create(root / name, name)
    r = p.current_run()
    r.ensure_dir()
    ti2, ti3 = chart(r.dir, repeats=3)
    ti2.rename(r.chart_ti2)
    ti3.rename(r.measurement_ti3)
    if black_and_white:
        profile.make(Reading.of_files(r.measurement_ti3, r.chart_ti2), r.dir,
                     measurement=r.measurement_ti3, settings={}, project=name)
    return p, r


@pytest.mark.parametrize("name", ["Greyscale", "greyscale", "GREYSCALE"])
def test_a_project_of_that_name_and_its_black_and_white_profile(
        tmp_path, name):
    from core import run_delete
    from core.file_manager import Project, peek_project
    from core.measurement_target import MeasurementTarget
    p, r = _project(tmp_path, name)
    assert r.has_greyscale and not r.built_profile_icc().exists()
    assert not any(x.profile for x in peek_project(p.root).runs)
    p.duplicate_run(r)          # a project's only run is not listed in detail
    plan = run_delete.plan_for(p, MeasurementTarget(profile_run=r.id))
    assert plan.bw_profile == "greyscale.icc" and not plan.has_profile
    p.root.rename(tmp_path / "Paper")
    p = Project.load(tmp_path / "Paper")
    p.rename("Paper")
    r = Project.load(tmp_path / "Paper").current_run()
    assert profile.load(r.dir) and not profile.load(r.dir).stale
    assert r.measurement_ti3.name == "Paper.ti3" and r.measurement_ti3.exists()
    assert not r.built_profile_icc().exists()
    # and back again
    p.root.rename(tmp_path / name)
    p = Project.load(tmp_path / name)
    p.rename(name)
    r = Project.load(tmp_path / name).current_run()
    assert profile.load(r.dir) and not r.built_profile_icc().exists()
    copy = p.duplicate_run(r)
    copy = copy[0] if isinstance(copy, tuple) else copy
    assert profile.load(copy.dir)
    r.reset_chart_artefacts()                   # a new chart: kept in old/
    assert not r.has_greyscale and not r.measurement_ti3.exists()
    assert list((r.dir / "old").rglob("greyscale.icc"))
    assert list((r.dir / "old").rglob("*.ti3"))


@pytest.mark.parametrize("name", ["Greyscale", "greyscale"])
def test_a_project_of_that_name_with_a_colour_profile(tmp_path, name):
    from core import run_delete
    from core.file_manager import Project, peek_project
    from core.measurement_target import MeasurementTarget
    from workflow.chart_integrity import _bw_profile_exists
    p, r = _project(tmp_path, name, black_and_white=False)
    (r.dir / f"{name}.icc").write_bytes(RGB)
    assert r.built_profile_icc().read_bytes() == RGB and not r.has_greyscale
    assert not _bw_profile_exists(r) and profile.load(r.dir) is None
    assert all(x.profile for x in peek_project(p.root).runs)
    p.duplicate_run(r)          # a project's only run is not listed in detail
    plan = run_delete.plan_for(p, MeasurementTarget(profile_run=r.id))
    assert plan.has_profile and not plan.bw_profile
    p.root.rename(tmp_path / "Paper")
    p = Project.load(tmp_path / "Paper")
    p.rename("Paper")
    r = Project.load(tmp_path / "Paper").current_run()
    assert (r.dir / "Paper.icc").read_bytes() == RGB
    r.reset_chart_artefacts()
    assert list((r.dir / "old").rglob("Paper.icc"))


def test_a_name_that_would_hide_the_black_and_white_profile_is_refused(
        tmp_path):
    from core.file_manager import Project, ProjectRenameRefused
    p, r = _project(tmp_path, "Paper")
    (r.dir / "Paper.icc").write_bytes(RGB)      # both in one run, by hand
    p.root.rename(tmp_path / "greyscale")
    p = Project.load(tmp_path / "greyscale")
    with pytest.raises(ProjectRenameRefused):
        p.rename("greyscale")
    r = p.current_run()
    assert profile.load(r.dir) and (r.dir / "Paper.icc").read_bytes() == RGB


def test_nothing_half_written_stays_and_the_build_is_no_worse(
        run, monkeypatch):  # noqa: F811
    real = os.replace

    def full(a, b):
        if str(b).endswith(run.greyscale_print_icc.name):
            raise OSError(28, "No space left on device")
        return real(a, b)
    monkeypatch.setattr(os, "replace", full)
    from workflow.bw_mode.correction import Reading
    ti3 = run.measurement_ti3
    made = profile.make(Reading.of_files(ti3, run.chart_ti2), run.dir,
                        measurement=ti3, settings={}, project="Paper")
    assert made.path.is_file() and not profile.load(run.dir).stale
    assert not [q for q in run.dir.iterdir() if q.name.endswith(".part")]
    assert not run.greyscale_print_icc.exists()


# ------------------------------------------------------------ the click
@pytest.fixture
def click(monkeypatch, tmp_path):
    """The folder it is installed into, and the windows that follow."""
    class Click:
        folder, said, asked, answer = tmp_path / "installed", [], [], None
    c = Click()
    c.said, c.asked = [], []
    monkeypatch.setenv("CHROMIQ_ICC_INSTALL_DIR", str(c.folder))

    class Box:
        def __init__(self, title, body, *_a, **_kw):
            c.said.append((title, body))

        def exec(self):
            return 0

    class Ask:
        def __init__(self, dest):
            self.dest = dest

        def ask(self):
            c.asked.append(self.dest)
            return c.answer(self.dest) if c.answer else None
    monkeypatch.setattr(bw_icc, "InfoDialog", Box)
    monkeypatch.setattr(install_profile, "InstallNameDialog",
                        lambda _parent, dest: Ask(dest))
    return c


def _said_inside(icc) -> str:
    from core.icc_text import parse_text_description
    a, u = parse_text_description(_tags(icc.read_bytes())[b"desc"])
    return u or a


def test_it_installs_through_the_one_door(bw, click):
    folder, log = bw.path.parent, []
    # as ChromIQ 4.3.138 left it: the file for programs was never made
    kept = folder / "Black and white only.icc"
    kept.unlink()
    first = bw_icc.install(None, folder, log.append)
    assert first.parent == click.folder and first.is_file() and kept.is_file()
    assert first.stem.startswith("Black and white only - ")
    assert _said_inside(first) == first.stem
    assert log == [f"[OK] Profile installed to {first}"] and not click.asked
    title, body = click.said[-1]
    assert title == "The black and white profile is installed"
    assert first.stem in body and "Black point compensation" in body
    # again, as after a new build: the usual question, and Cancel
    assert bw_icc.install(None, folder) is None and click.asked == [first]
    click.answer = lambda dest: dest                            # Replace
    first.write_bytes(b"old")
    assert bw_icc.install(None, folder) == first
    assert first.read_bytes()[36:40] == b"acsp"
    click.answer = lambda dest: dest.with_name("Paper.icc")     # another name
    other = bw_icc.install(None, folder)
    assert other.name == "Paper.icc"
    assert _said_inside(other) == "Black and white only - Paper"
    assert "Black and white only - Paper" in click.said[-1][1]


def test_a_project_that_may_only_be_read(bw, click, monkeypatch):
    folder = bw.path.parent
    kept, real = folder / "Black and white only.icc", export.write
    kept.write_bytes(b"of an earlier build")

    def write(bw, into=None):
        if into is None:
            raise PermissionError(13, "Permission denied", str(kept))
        return real(bw, into)
    monkeypatch.setattr(export, "write", write)
    dest = bw_icc.install(None, folder)
    assert dest.parent == click.folder and _said_inside(dest) == dest.stem
    assert dest.read_bytes()[16:20] == b"RGB "
    assert kept.read_bytes() == b"of an earlier build"


@pytest.fixture
def old_file(bw):
    """The run's file as an earlier version of ChromIQ calculated it."""
    from workflow.bw_mode.profile import BWProfile
    c = Correction(bw.greys, smoothed=False)
    c.sent = np.clip(c.sent + .02 * np.sin(np.pi * c.sent), 0, 1)
    export.write(BWProfile(bw.path, bw.record, bw.greys, c))
    assert export.outdated(bw) and bw_icc.to_install_again(bw)
    kept = bw.path.parent / "Black and white only.icc"
    return kept, kept.read_bytes()


def test_cancel_keeps_the_older_file_and_the_reminder(bw, click, old_file):
    kept, was = old_file
    there = click.folder / f"{export.installed_name(bw)}.icc"
    click.folder.mkdir()
    there.write_bytes(was)
    assert bw_icc.install(None, bw.path.parent) is None     # Cancel
    assert click.asked == [there] and there.read_bytes() == was
    assert kept.read_bytes() == was and bw_icc.to_install_again(bw)
    click.answer = lambda dest: dest                        # Replace
    assert bw_icc.install(None, bw.path.parent) == there
    assert kept.read_bytes() != was and not export.outdated(bw)
    assert not bw_icc.to_install_again(bw)


def test_a_failed_copy_keeps_the_older_file_and_the_reminder(
        bw, click, old_file, monkeypatch):
    from workflow import profile_builder
    kept, was = old_file

    def full(*_a, **_kw):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(profile_builder, "install_profile_file", full)
    assert bw_icc.install(None, bw.path.parent) is None
    assert "No space left" in click.said[-1][1]
    assert kept.read_bytes() == was and bw_icc.to_install_again(bw)


def test_the_reminder_ends_in_a_project_that_may_only_be_read(
        bw, click, old_file, monkeypatch):
    kept, was = old_file
    real = export.write

    def write(bw, into=None):
        if into is None:
            raise PermissionError(13, "Permission denied", str(kept))
        return real(bw, into)
    monkeypatch.setattr(export, "write", write)
    there = bw_icc.install(None, bw.path.parent)
    assert kept.read_bytes() == was and export.outdated(bw)
    assert not bw_icc.to_install_again(bw)
    there.write_bytes(was)
    assert bw_icc.to_install_again(bw)


def test_its_name_does_not_follow_the_setting_for_colour_profiles(
        bw, click, settings):  # noqa: F811
    settings.set("install_named_by_description", False)
    assert bw_icc.install(None, bw.path.parent).stem.startswith(export.NAME)


def test_after_a_new_measurement_or_a_failure_it_says_why(
        bw, click, monkeypatch):
    from workflow import profile_builder
    folder, log = bw.path.parent, []

    def locked(*_a, **_kw):
        raise PermissionError("not allowed")
    with monkeypatch.context() as m:
        m.setattr(profile_builder, "install_profile_file", locked)
        assert bw_icc.install(None, folder, log.append) is None
    assert log == ["[ERROR] Install failed: not allowed"]
    assert "not allowed" in click.said[-1][1]
    ti3 = next(folder.glob("*.ti3"))
    ti3.write_text(ti3.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    assert bw_icc.install(None, folder) is None
    assert "measurement has changed" in click.said[-1][1]
    assert not click.folder.exists() or not list(click.folder.iterdir())


# ------------------------------------------------------------ the button
def test_build_profile_shows_it_only_with_a_profile_that_is_valid(tab, run, tmp_path):  # noqa: F811
    from workflow.bw_mode.correction import Reading
    plain = tmp_path / "plain" / "Paper.ti3"     # without the mark's file
    plain.parent.mkdir()
    for p in (run.chart_ti2, run.measurement_ti3):
        shutil.copy(p, plain.parent)
    ti3 = run.measurement_ti3
    usual = tab._log.placeholderText()
    tab.set_ti3_path(ti3)
    page = tab._bw_page
    assert page.active and page.install_row.isHidden()
    assert tab._install_btn.isHidden()
    assert "black and white profile" in tab._log.placeholderText()
    profile.make(Reading.of_files(ti3, run.chart_ti2), run.dir,
                 measurement=ti3, settings={}, project="Paper")
    tab.set_ti3_path(plain)
    assert tab._log.placeholderText() == usual
    assert not tab._install_btn.isHidden()
    tab.set_ti3_path(ti3)
    assert not page.install_row.isHidden()
    assert not tab._install_btn.isEnabled()
    ti3.write_text(ti3.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    tab.set_ti3_path(plain)
    tab.set_ti3_path(ti3)
    assert page.install_row.isHidden()


def test_the_window_after_the_build_has_it(bw, tab, monkeypatch):  # noqa: F811
    asked = []
    monkeypatch.setattr(bw_icc, "install", lambda _p, f, _say: asked.append(f))
    w = bw_profile.BuiltDialog(tab, bw)
    try:
        assert not asked                            # never by itself
        w.install_btn.click()
        assert asked == [bw.path.parent]
        # Like the window for colour profiles: in the row, between the other
        # two, and no (i).
        from ui.tooltip_button import TooltipButton
        assert not w.findChildren(TooltipButton)
        row = w.layout().itemAt(w.layout().count() - 1).layout()
        there = [row.itemAt(i).widget() for i in range(row.count())]
        assert there[:3] == [w.pictures, w.install_btn, None]
        assert there[3].text() == "Done" and len(there) == 4
        for word in ("Relative colorimetric", "Black point compensation",
                     "Perceptual", "never both"):
            assert word in w.other_way.text()
    finally:
        w.deleteLater()


# ------------------------------------------------------ stopping, quitting
def test_stopped_before_the_first_copy_and_quitting_while_it_saves(
        window, root, tmp_path, qtbot, monkeypatch):  # noqa: F811
    from workflow.bw_mode.pictures import Stopped

    def slow(*_a, stop, **_kw):
        import time
        while not stop():
            time.sleep(.01)
        raise Stopped
    w = window(start_with=make(root, "Paper", 3, paper="Rag"))
    w._add([picture(tmp_path / "a.tif")])
    monkeypatch.setattr(pictures, "save_copy", slow)
    w.show()
    w._run_btn.click()
    qtbot.waitUntil(lambda: w._save is not None)
    w.reject()                                      # Cancel: it stays open
    qtbot.waitUntil(lambda: w._save is None, timeout=30000)
    assert w.isVisible() and w._said.text() == "Stopped. No copy was saved."
    w._run_btn.click()
    qtbot.waitUntil(lambda: w._save is not None)
    done = []
    w.finished.connect(done.append)
    assert not w.quit_then
    w.close()                 # as every way to quit ChromIQ closes a window
    qtbot.waitUntil(lambda: bool(done), timeout=30000)
    assert not w.isVisible() and w.quit_then


def test_the_close_button_only_stops_and_the_quit_shortcut_quits(
        window, root, tmp_path, monkeypatch):  # noqa: F811
    from PyQt6.QtGui import QCloseEvent, QShortcut
    from types import SimpleNamespace
    w = window(start_with=make(root, "Paper", 3))
    stopped = []
    w._save = SimpleNamespace(stopped=SimpleNamespace(
        set=lambda: stopped.append(1)))
    e = QCloseEvent()
    monkeypatch.setattr(QCloseEvent, "spontaneous", lambda _e: True)
    w.closeEvent(e)
    assert stopped == [1] and not e.isAccepted() and not w.quit_then
    from ui.keyboard_help import BINDINGS
    key = next(k for k in w.findChildren(QShortcut)
               if k.key().toString() == BINDINGS["quit"])
    key.activated.emit()
    assert stopped == [1, 1] and w.quit_then
    w._save = None


def test_quit_in_the_mac_menu_and_the_dock_reaches_the_window(window, root):  # noqa: F811
    """macOS answers it with nothing while a modal window is open that does
    not allow it. Proved on screen; here: who allows it."""
    from PyQt6.QtWidgets import QDialog
    from core.macos_quit import let_quit_through, wants_quit
    w = window(start_with=make(root, "Paper", 3))
    over = QDialog(w)                                      # an (i)
    assert wants_quit(w) and wants_quit(over) and not wants_quit(QDialog())
    assert not let_quit_through(over)           # no Cocoa window here


# ------------------------------------------------------ a small window
def test_a_small_window_scrolls_and_a_large_one_does_not(window, root, qtbot):  # noqa: F811
    from ui.styles import APP_STYLESHEET
    w = window(start_with=make(root, "Paper", 3, paper="Rag", tone="Dark"))
    w.setStyleSheet(APP_STYLESHEET)
    w.show()
    bar = w._rows.verticalScrollBar()
    for size, scrolls in (((1500, 900), False), ((1093, 560), True),
                          ((1500, 900), False)):
        w.resize(*size)
        qtbot.waitUntil(lambda: (w.width(), w.height()) == size)
        qtbot.waitUntil(lambda: (bar.maximum() > 0) is scrolls)
        assert w._rows.horizontalScrollBar().maximum() == 0
    # the two buttons that matter are never scrolled away
    assert not w._rows.isAncestorOf(w._run_btn)
