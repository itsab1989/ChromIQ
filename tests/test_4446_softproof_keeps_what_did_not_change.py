"""Soft-proof (4.3.146): the same pixels as before, worked out off the window's
thread, and only the steps whose inputs changed.

Before, every change (also of the mark colour) wrote three compressed pictures
and ran every cctiff pass again, 2.7 s of it in the window's own thread for a
24-megapixel picture. The numbers must not move by one, so the calculation as
it was up to 4.3.145 stands here as the reference.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.argyll_env import argyll_tool  # noqa: E402
from workflow import softproof_runner as SP  # noqa: E402

PROFILES = Path(__file__).resolve().parent.parent / "assets/profiles"
SRGB = PROFILES / "sRGB.icm"
ADOBE = PROFILES / "ClayRGB1998.icm"
P3 = PROFILES / "DisplayP3.icm"


def _folders():
    return set(Path(tempfile.gettempdir()).glob("chromiq_softproof_*"))


@pytest.fixture
def picture(tmp_path):
    """Adobe RGB numbers with colours sRGB (the "printer" here) cannot hold;
    higher than one band of rows, and not a multiple of it."""
    y, x = np.mgrid[0:601, 0:97]
    a = np.dstack([x * 2.6, y * 0.42, (x * 3 + y) % 256]).astype(np.uint8)
    p = tmp_path / "photo.png"
    Image.fromarray(a).save(p)
    return p


def _until(qapp, true, seconds=60.0):
    end = time.monotonic() + seconds
    while not true() and time.monotonic() < end:
        qapp.processEvents()
        time.sleep(0.005)
    return true()


def ended(qapp, r):
    assert _until(qapp, lambda: not r.busy), "the proof did not end"


@pytest.fixture
def made(qapp, monkeypatch, tmp_path):
    """A runner on the real cctiff, with its passes, answers and threads."""
    tool = argyll_tool("cctiff")
    if not Path(str(tool)).exists():
        pytest.skip("no ArgyllCMS")
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    # a temp folder of its own: other workers' tests make proofs too
    (tmp_path / "T").mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "T"))
    before = _folders()
    s = AppSettings()
    s.set("argyll_bin_path", str(Path(str(tool)).parent))
    argyll = ArgyllRunner(s)
    r = SP.SoftproofRunner(argyll, s)
    r.passes, r.results, r.errors, r.threads = [], [], [], []
    run = argyll.run

    def counted(tool, args, *a, **k):
        r.passes.append(Path(args[-1]).name)
        return run(tool, args, *a, **k)
    monkeypatch.setattr(argyll, "run", counted)
    for name in ("prepare_input_tiff", "_compute"):
        def noted(*a, _f=getattr(SP, name), _n=name, **k):
            r.threads.append((_n, threading.current_thread()
                              is threading.main_thread()))
            return _f(*a, **k)
        monkeypatch.setattr(SP, name, noted)
    r.finished.connect(r.results.append)
    r.error.connect(r.errors.append)
    r.argyll = argyll

    def proof(**kw):
        r.passes.clear()
        r.run(SP.SoftproofParams(**kw))
        ended(qapp, r)
        assert not r.errors, r.errors
        return r.results[-1]
    r.proof = proof
    yield r
    r.cleanup()
    assert _until(qapp, lambda: not (_folders() - before)), "a folder stayed"


def _pixels(path):
    with Image.open(path) as i:
        return np.asarray(i.convert("RGB")).copy()


# ------------------------------------------------ the calculation as it was
def _old(folder, picture, printer, source=ADOBE, intent="r", display=None,
         paper_white=False, threshold=2.0, colour=(128, 128, 128)):
    def cctiff(out, inp, chain, intent):
        args = [x for p in chain for x in ("-i", intent, str(p))]
        subprocess.run([str(argyll_tool("cctiff")), *args, str(inp), str(out)],
                       check=True, capture_output=True, timeout=300)
        return out

    def lab_of(path):
        arr = np.asarray(Image.open(path)).astype(np.float32)
        return np.dstack([
            arr[..., 0] * 100.0 / 255.0,
            np.where(arr[..., 1] < 128, arr[..., 1], arr[..., 1] - 256.0),
            np.where(arr[..., 2] < 128, arr[..., 2], arr[..., 2] - 256.0)])
    folder.mkdir()
    inp = folder / "input.tif"
    Image.open(picture).convert("RGB").save(inp, compression="tiff_lzw")
    ref = cctiff(folder / "r.tif", inp, [source], "r")
    oog = cctiff(folder / "o.tif", inp, [source, printer, printer], "r")
    shown = "a" if paper_white else intent
    prev = oog if shown == "r" else cctiff(
        folder / "p.tif", inp, [source, printer, printer], shown)
    de = np.sqrt(((lab_of(ref) - lab_of(oog)) ** 2).sum(-1))
    mask = de > threshold
    rgb = (_pixels(cctiff(folder / "d.tif", prev, [display], "r"))
           if display else SP.lab_d50_to_srgb_array(lab_of(prev)))
    marked = rgb.copy()
    marked[mask] = np.array(colour, np.uint8)
    return _pixels(inp), rgb, marked, 100.0 * float(mask.mean())


CASES = {
    "as it opens": {},
    "perceptual": dict(intent="p"),
    "monitor profile": dict(display_profile=P3),
    "paper white": dict(paper_white=True),
    "paper white, monitor": dict(paper_white=True, display_profile=P3),
    "threshold": dict(threshold=7.5),
    "mark colour": dict(highlight="magenta"),
}


def test_every_pixel_and_the_figure_are_what_they_were(made, picture, tmp_path):
    """One window, every kind of change after the other (so with whatever was
    kept from the ones before), then each against the old calculation."""
    for i, (name, kw) in enumerate(CASES.items()):
        r = made.proof(image_path=picture, printer_profile=SRGB,
                       source_choice="adobergb", **kw)
        old = _old(tmp_path / str(i), picture, SRGB,
                   intent=kw.get("intent", "r"),
                   display=kw.get("display_profile"),
                   paper_white=kw.get("paper_white", False),
                   threshold=kw.get("threshold", 2.0),
                   colour=(255, 0, 255) if "highlight" in kw else (128, 128, 128))
        new = (*map(_pixels, (r.original_path, r.proof_path, r.highlight_path)),
               r.oog_percent)
        for what, a, b in zip(("picture", "proof", "marked"), new, old):
            assert np.array_equal(a, b), f"{name}: {what} differs"
        assert new[3] == old[3], name
        assert 0 < r.oog_percent < 100, "this picture proves nothing"
        assert (r.paper_white_rgb is not None) == ("paper_white" in kw)


def test_only_what_changed_is_worked_out_again(made, picture):
    base = dict(image_path=picture, printer_profile=SRGB,
                source_choice="adobergb", display_profile=P3)
    first = made.proof(**base)
    assert made.passes == ["ref_lab.tif", "proof_oog_lab.tif", "proof_display.tif"]
    made.threads.clear()
    r = made.proof(**base, threshold=5.0)
    assert made.passes == [] and r.proof_path == first.proof_path
    assert r.highlight_path != first.highlight_path
    made.proof(**base, highlight="cyan")
    assert made.passes == []
    made.proof(**base, intent="p")
    assert made.passes == ["proof_preview_lab.tif", "proof_display.tif"]
    made.proof(**{**base, "printer_profile": P3})
    assert made.passes == ["proof_oog_lab.tif", "proof_display.tif"]
    made.proof(**{**base, "source_choice": "prophoto"})
    assert made.passes[0] == "ref_lab.tif"
    assert [n for n, _ in made.threads if n == "prepare_input_tiff"] == []


def test_a_file_saved_again_under_the_same_name_is_read_again(made, picture,
                                                              tmp_path):
    printer = tmp_path / "printer.icc"
    shutil.copy(SRGB, printer)
    base = dict(image_path=picture, printer_profile=printer,
                source_choice="adobergb")
    a = _pixels(made.proof(**base).proof_path)
    shutil.copy(P3, printer)
    b = _pixels(made.proof(**base).proof_path)
    assert made.passes == ["proof_oog_lab.tif"] and not np.array_equal(a, b)
    Image.fromarray(255 - _pixels(picture)).save(picture)
    r = made.proof(**base)
    assert made.passes[0] == "ref_lab.tif"
    assert np.array_equal(_pixels(r.original_path), _pixels(picture))


def test_nothing_heavy_runs_in_the_windows_thread(made, picture):
    made.proof(image_path=picture, printer_profile=SRGB)
    assert made.threads == [("prepare_input_tiff", False), ("_compute", False)]


def test_the_latest_wish_wins_and_no_older_result_is_told(made, picture, qapp):
    for t in (3.0, 4.0, 5.0):
        made.run(SP.SoftproofParams(image_path=picture, printer_profile=SRGB,
                                    source_choice="adobergb", threshold=t))
        qapp.processEvents()
    ended(qapp, made)
    assert len(made.results) == 1 and not made.errors
    got = made.results[0].oog_percent
    assert got == made.proof(image_path=picture, printer_profile=SRGB,
                             source_choice="adobergb", threshold=5.0).oog_percent
    assert got != made.proof(image_path=picture, printer_profile=SRGB,
                             source_choice="adobergb", threshold=3.0).oog_percent


@pytest.mark.parametrize("steps", range(5))
def test_a_superseded_proof_says_nothing_wherever_it_was(made, picture, qapp, steps):
    made.run(SP.SoftproofParams(image_path=picture, printer_profile=SRGB,
                                source_choice="adobergb"))
    _until(qapp, lambda: len(made.passes) + len(made.threads) >= steps)
    made.supersede()
    ended(qapp, made)
    for _ in range(20):
        qapp.processEvents()
    assert not made.results and not made.errors


def test_the_shown_files_stay_until_the_next_proof_is_told(made, picture, qapp):
    base = dict(image_path=picture, printer_profile=SRGB, source_choice="adobergb")
    first = made.proof(**base)
    there = []
    made.finished.connect(lambda r: there.append(Path(first.highlight_path).is_file()))
    made.run(SP.SoftproofParams(**{**base, "image_path": picture.with_name("gone.png")}))
    ended(qapp, made)
    assert made.errors and Path(first.proof_path).is_file(), "the window shows it"
    made.errors.clear()
    made.proof(**base, threshold=9.0)
    assert there == [True] and not Path(first.highlight_path).exists()
    for i in range(4):
        made.proof(**base, threshold=1.0 + i, intent="rp"[i % 2])
    assert len([f for f in made._work.rglob("*") if f.is_file()]) <= 8


@pytest.mark.parametrize("steps", range(5))
def test_closing_in_the_middle_leaves_nothing(made, picture, qapp, steps):
    before = _folders()
    made.run(SP.SoftproofParams(image_path=picture, printer_profile=SRGB,
                                source_choice="adobergb"))
    _until(qapp, lambda: len(made.passes) + len(made.threads) >= steps)
    made.cleanup()
    assert not made.argyll.is_running and not made.busy
    assert _until(qapp, lambda: not (_folders() - before))
    for _ in range(20):
        qapp.processEvents()
    assert not made.results and not made.errors


def test_an_unreadable_picture_is_told_as_before(made, tmp_path, qapp):
    bad = tmp_path / "bad.png"
    bad.write_bytes(b"no picture")
    made.run(SP.SoftproofParams(image_path=bad, printer_profile=SRGB))
    ended(qapp, made)
    assert len(made.errors) == 1 and "bad.png" in made.errors[0]
    made.errors.clear()
    good = tmp_path / "good.png"
    Image.new("RGB", (40, 30), (200, 20, 20)).save(good)
    made.proof(image_path=good, printer_profile=SRGB)      # and it goes on


def test_a_tool_of_somebody_else_is_waited_for(made, picture, qapp, monkeypatch):
    """The ArgyllRunner is idle while the picture is read; whoever takes it
    then is waited for, and the proof does not fail."""
    busy = [False]
    real = type(made.argyll).is_running
    monkeypatch.setattr(type(made.argyll), "is_running",
                        property(lambda me: busy[0] or real.fget(me)))
    made.run(SP.SoftproofParams(image_path=picture, printer_profile=SRGB))
    busy[0] = True
    end = time.monotonic() + 0.6
    _until(qapp, lambda: time.monotonic() > end)
    assert made.busy and not made.passes
    busy[0] = False
    ended(qapp, made)
    assert made.results and not made.errors


# ------------------------------------------------------------ the window
@pytest.fixture
def window(made, qapp, monkeypatch):
    import ui.dialogs.softproof_dialog as SD
    monkeypatch.setattr(SD, "detect_display_profile", lambda: None)
    w = SD.SoftproofDialog(made.argyll, made._settings)
    yield w
    w.reject()
    w.deleteLater()


def _proofed(qapp, w):
    assert _until(qapp, lambda: w._result is not None and not w._softproof.busy
                  and not w._rerun_timer.isActive())


@pytest.mark.parametrize("marks", (True, False))
def test_a_saved_proof_is_the_file_it_always_was(window, picture, qapp, tmp_path,
                                                 monkeypatch, marks):
    import ui.dialogs.softproof_dialog as SD
    w = window
    w._highlight_cb.setChecked(marks)
    w._set_image(picture)
    w._use_profile(SRGB)
    _proofed(qapp, w)
    shown = w._current_display_path()
    lzw = tmp_path / "as-it-was.tif"            # the temporary file of 4.3.145
    Image.fromarray(_pixels(shown)).save(lzw, compression="tiff_lzw")
    for ext in ("tif", "TIFF", "png", "jpg"):
        out, old = tmp_path / f"new.{ext}", tmp_path / f"old.{ext}"
        monkeypatch.setattr(SD, "save_file_dialog", lambda *a, **k: str(out))
        w._on_save_proof()
        Image.open(lzw).save(old)
        assert out.read_bytes() == old.read_bytes(), ext
    assert Image.open(tmp_path / "new.tif").info["compression"] == "tiff_lzw"


def test_a_new_picture_is_never_covered_by_the_old_ones_proof(window, picture,
                                                              qapp, tmp_path):
    w = window
    w._set_image(picture)
    w._use_profile(SRGB)
    w._rerun_timer.stop()
    w._do_rerun()
    assert w._softproof.busy
    other = tmp_path / "other.png"
    Image.new("RGB", (50, 40), (10, 200, 30)).save(other)
    told = []
    w._softproof.finished.connect(told.append)
    w._set_image(other)
    _proofed(qapp, w)
    assert [_pixels(r.original_path).shape for r in told] == [(40, 50, 3)]


def test_the_gamut_view_leaves_the_kept_picture_alone(window, picture, qapp):
    """Its small copy of the picture was written over the proof's input."""
    w = window
    w._set_image(picture)
    w._use_profile(SRGB)
    _proofed(qapp, w)
    kept = Path(w._result.original_path)
    was = kept.read_bytes()
    w._show_view(1)
    assert _until(qapp, lambda: not w._gamut_busy, 120)
    assert w._image_gam, "no gamut was built; this test proves nothing"
    assert kept.read_bytes() == was
