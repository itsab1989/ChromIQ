"""4.3.146, found in the review: an exception outside the worker thread (a picture with a damaged profile inside, a full
disk) left the soft proof "at work" for good, and every later one only waited. Each step ends the run now."""
from __future__ import annotations

import errno
import threading
import time
from pathlib import Path

import pytest
from PIL import Image

from tests.test_4446_softproof_keeps_what_did_not_change import (   # noqa: F401 - fixtures
    ADOBE, P3, SP, SRGB, _folders, _until, ended, made, picture)


def _break(monkeypatch, where: str):
    """One step fails once. Returns what was asked for when it did."""
    hit = []

    def once(real):
        def f(*a, **k):
            if not hit and applies(*a):
                hit.append(a)
                raise boom
            return real(*a, **k)
        return f
    boom = OSError(errno.ENOSPC, "No space left on device")
    applies = lambda *a: True       # noqa: E731
    if where == "resolve":
        boom = TypeError("type complex doesn't define __round__ method")
        monkeypatch.setattr(SP, "resolve_source_profile", once(SP.resolve_source_profile))
    elif where == "mkdir":
        applies = lambda p, *a: "chromiq_softproof_" in str(p)       # noqa: E731
        monkeypatch.setattr(Path, "mkdir", once(Path.mkdir))
    elif where == "mkdtemp":
        monkeypatch.setattr(SP.tempfile, "mkdtemp", once(SP.tempfile.mkdtemp))
    elif where == "white":
        applies = lambda im, to, *a: Path(str(to)).name == "white_in.tif"       # noqa: E731
        monkeypatch.setattr(Image.Image, "save", once(Image.Image.save))
    elif where == "thread":
        boom = RuntimeError("can't start new thread")
        monkeypatch.setattr(SP._Job, "start", once(SP._Job.start))
    return hit


WHERE = ("resolve", "mkdir", "mkdtemp", "white", "thread")


@pytest.mark.parametrize("where", WHERE)
def test_it_is_told_and_the_next_proof_works(made, picture, qapp, monkeypatch, where):
    want = dict(image_path=picture, printer_profile=SRGB, source_choice="custom", custom_source=ADOBE, paper_white=True)
    hit = _break(monkeypatch, where)
    made.run(SP.SoftproofParams(**want))
    assert _until(qapp, lambda: made.errors or made.results, 30)
    assert hit and len(made.errors) == 1 and not made.results and not made.busy
    made.errors.clear()
    assert made.proof(**want).paper_white_rgb


@pytest.mark.parametrize("where", WHERE)
def test_a_proof_that_waits_starts_after_the_failure(made, picture, qapp, monkeypatch, where):
    """Asked for while the failing one is at work: it gets its turn, and the old one's error is not told."""
    want = dict(image_path=picture, printer_profile=SRGB, source_choice="custom", custom_source=ADOBE, paper_white=True)
    hit = _break(monkeypatch, where)
    fail, asked = made._fail, []

    def meanwhile(message):
        if not asked:
            asked.append(made.busy)
            made.run(SP.SoftproofParams(**{**want, "custom_source": P3}))
        fail(message)
    monkeypatch.setattr(made, "_fail", meanwhile)
    made.run(SP.SoftproofParams(**want))
    assert _until(qapp, lambda: made.results, 30)
    assert hit and asked == [True] and not made.errors
    ended(qapp, made)
    assert made._params.custom_source == P3


def test_a_tool_that_cannot_be_started_ends_the_run_too(made, picture, qapp, monkeypatch):
    run, hit = made.argyll.run, []

    def once(*a, **k):
        if not hit:
            hit.append(1)
            raise OSError("no such program")
        return run(*a, **k)
    monkeypatch.setattr(made.argyll, "run", once)
    made.run(SP.SoftproofParams(image_path=picture, printer_profile=SRGB))
    assert _until(qapp, lambda: made.errors, 30)
    assert not made.busy and not made._tool_running
    made.errors.clear()
    made.proof(image_path=picture, printer_profile=SRGB)


@pytest.mark.parametrize("name", ("ref_lab.tif", "proof_oog_lab.tif", "proof_display.tif"))
def test_half_a_picture_from_cctiff_is_not_kept(made, picture, qapp, monkeypatch, name):
    """What cctiff leaves on a full disk, with exit code 0."""
    want = dict(image_path=picture, printer_profile=SRGB, source_choice="custom", custom_source=ADOBE, display_profile=P3)
    run, hit = made.argyll.run, []

    def cut(tool, args, *a, on_finish, **k):
        def done(code):
            if Path(args[-1]).name == name and not hit:
                hit.append(1)
                Path(args[-1]).write_bytes(Path(args[-1]).read_bytes()[:3])
            on_finish(code)
        return run(tool, args, *a, on_finish=done, **k)
    monkeypatch.setattr(made.argyll, "run", cut)
    made.run(SP.SoftproofParams(**want))
    assert _until(qapp, lambda: made.errors or made.results, 30)
    assert hit and made.errors and not made.results
    made.errors.clear()
    made.proof(**want)


# --------------------------------------------------------- quitting
def test_quitting_waits_for_the_folder_of_a_window_just_closed(made, picture, qapp, monkeypatch):
    real = SP.prepare_input_tiff

    def slowly(*a, **k):
        time.sleep(0.2)
        return real(*a, **k)
    monkeypatch.setattr(SP, "prepare_input_tiff", slowly)
    made.run(SP.SoftproofParams(image_path=picture, printer_profile=SRGB))
    made.cleanup()
    assert _folders(), "it was over before the window closed: nothing was tested"
    SP._wait_for_closed_windows()
    assert not _folders() and not SP._LEFT


def test_quitting_never_waits_longer_than_half_a_second(made, picture, qapp, monkeypatch):
    go_on = threading.Event()
    monkeypatch.setattr(SP, "prepare_input_tiff", lambda *a, **k: go_on.wait(30))
    made.run(SP.SoftproofParams(image_path=picture, printer_profile=SRGB))
    made.cleanup()
    start = time.monotonic()
    SP._wait_for_closed_windows()
    took = time.monotonic() - start
    go_on.set()
    assert 0.4 < took < 5


# --------------------------------------------------------- the bar below the 3D view
@pytest.mark.parametrize("language", ("en", "de", "es", "fr", "ru"))
def test_nothing_lies_on_the_numbers_below_the_3d_view(made, qapp, qtbot, monkeypatch, language):
    import core.i18n as i18n
    import ui.dialogs.softproof_dialog as SD
    monkeypatch.setattr(SD, "detect_display_profile", lambda: None)
    before = i18n.current_language()
    i18n.set_language(language)
    try:
        w = SD.SoftproofDialog(made.argyll, made._settings)
    finally:
        i18n.set_language(before)
    qtbot.addWidget(w)
    w.show()
    w._show_view(1)
    qtbot.wait(50)
    bar = w._gamut_controls
    shown = [x for x in bar.findChildren(SD.QWidget) if x.parent() is bar and x.isVisible()]
    assert len(shown) == 14
    for i, a in enumerate(shown):
        assert a.width() >= a.minimumSizeHint().width() and bar.rect().contains(a.geometry()), (language, a)
        for b in shown[i + 1:]:
            assert not a.geometry().intersects(b.geometry()), (language, a.geometry(), b.geometry())
    beside = w._bottom_row.indexOf(bar) >= 0
    assert beside or language != "en"
    w.reject()
