# SPDX-License-Identifier: AGPL-3.0-or-later
"""The DCP Beta's raw reader (#223, Basti 2026-12-11): ChromIQ reads the raw
photo itself through LibRaw's C interface, a newer LibRaw the user picks is
checked in a separate process first, and Adobe DNG Converter is the fallback.

Order: user LibRaw (if set and healthy) > the LibRaw that comes with ChromIQ >
Adobe DNG Converter. Every refusal says what to do, with the official
download pages linked.
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QLabel  # noqa: E402

from core.settings import DEFAULTS  # noqa: E402
from workflow import dcp_texts  # noqa: E402
from workflow import dng_converter as dc  # noqa: E402
from workflow import libraw_capi as lc  # noqa: E402
from workflow import measurement_messages as M  # noqa: E402
from workflow import raw_photo as rp  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
HOMEBREW_LIBRAW = Path("/opt/homebrew/opt/libraw/lib/libraw_r.dylib")

pytestmark = pytest.mark.skipif(lc.builtin_library() is None,
                                reason="rawpy's LibRaw is not installed")


def _maker():
    spec = importlib.util.spec_from_file_location(
        "make_libraw_check_dng", ROOT / "scripts" / "make_libraw_check_dng.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _dng(tmp_path, name="chart.dng", **kw) -> Path:
    out = tmp_path / name
    _maker().make(out, **kw)
    return out


def _patch_means(img, info):
    return np.array([img[r - 1:r + 2, c - 1:c + 2].reshape(-1, 3).mean(axis=0)
                     for r, c in info["centres_binned"]])


@pytest.fixture(autouse=True)
def _fresh_health_cache():
    rp._CHECKS.clear()
    yield
    rp._CHECKS.clear()


# ---------------------------------------------------------------- the official links

EXPECTED_LINKS = {
    "libraw": "https://www.libraw.org/download",
    "github": "https://github.com/LibRaw/LibRaw",
    "adobe": "https://helpx.adobe.com/camera-raw/using/adobe-dng-converter.html",
    "homebrew": "https://brew.sh",     # round 3: where a Mac gets a loadable LibRaw
}


def test_the_download_links_are_the_official_landing_pages():
    """Opened 2026-12-11: LibRaw's own download page, LibRaw's repository on
    GitHub, Adobe's DNG Converter page with its macOS and Windows installers.
    Landing pages, never a versioned file."""
    assert dcp_texts.LIBRAW_DOWNLOAD_URL == EXPECTED_LINKS["libraw"]
    assert dcp_texts.LIBRAW_GITHUB_URL == EXPECTED_LINKS["github"]
    assert dcp_texts.DNG_CONVERTER_URL == EXPECTED_LINKS["adobe"]
    assert dcp_texts.HOMEBREW_URL == EXPECTED_LINKS["homebrew"]
    from core.help_markup import links
    assert links(dcp_texts.libraw_help()[1]) == [EXPECTED_LINKS["libraw"],
                                                 EXPECTED_LINKS["homebrew"],
                                                 EXPECTED_LINKS["github"]]
    assert links(dcp_texts.converter_help()[1]) == [EXPECTED_LINKS["adobe"]]
    for msg in (M.M_SCAN_RAW_UNSUPPORTED, M.M_SCAN_RAW_CONVERTER_FAILED):
        assert set(links(msg.body)) == set(EXPECTED_LINKS.values()) - {
            EXPECTED_LINKS["homebrew"]}, msg.id
    assert links(M.M_SCAN_RAW_UNREADABLE.body) == [EXPECTED_LINKS["adobe"]]
    assert links(M.M_SCAN_RAW_NO_READER.body) == [EXPECTED_LINKS["libraw"]]
    every = set()
    for text in (dcp_texts.libraw_help()[1], dcp_texts.converter_help()[1],
                 *(m.body for m in M.SCAN_DCP_MESSAGES)):
        every |= set(links(text))
    assert every == set(EXPECTED_LINKS.values())
    assert not any(u.endswith((".zip", ".dmg", ".exe", ".gz")) for u in every)


def test_every_translation_keeps_the_links_unchanged():
    from core.help_markup import links
    texts = [p for t in (dcp_texts.libraw_help(), dcp_texts.converter_help())
             for p in t[1].split("\n\n")]
    texts += [m.body for m in M.SCAN_DCP_MESSAGES]
    for path in sorted((ROOT / "data" / "i18n").glob("*.json")):
        cat = json.loads(path.read_text("utf-8"))
        for en in texts:
            if links(en) and en in cat:
                assert links(cat[en]) == links(en), (path.name, en[:60])


def test_a_marked_link_becomes_a_link_and_nothing_else_does():
    from core.help_markup import has_markup, strip_markup, to_html
    body = "Get it here:\n<https://www.libraw.org/download>"
    assert has_markup(body)
    assert '<a href="https://www.libraw.org/download">' in to_html(body)
    assert strip_markup(body) == "Get it here:\nhttps://www.libraw.org/download"
    for plain in ("see https://x.org for more", "a < b", "<http://x.org>"):
        assert not has_markup(plain)
        assert "<a " not in to_html(plain)


def test_an_info_window_with_a_link_opens_it_in_the_browser():
    QApplication.instance() or QApplication([])
    from ui.tooltip_button import _InfoDialog
    dlg = _InfoDialog(*dcp_texts.converter_help(), None, min_width=640)
    try:
        hits = [lab for lab in dlg.findChildren(QLabel)
                if EXPECTED_LINKS["adobe"] in lab.text()]
        assert hits and all(lab.openExternalLinks() for lab in hits)
        assert f'href="{EXPECTED_LINKS["adobe"]}"' in hits[0].text()
    finally:
        dlg.deleteLater()
    plain = _InfoDialog(*dcp_texts.light_help(), None)
    try:
        assert not any(lab.openExternalLinks() for lab in plain.findChildren(QLabel))
    finally:
        plain.deleteLater()


def test_the_help_sends_nobody_to_a_terminal():
    """Basti: "the user should not need to use external tools or the command
    line." No dcraw, no exiftool, no shell command in the scanner window's ⓘ."""
    allowed = "No other program and no command line is needed."
    for _t, body in (dcp_texts.format_help(), dcp_texts.camera_help(),
                     ("", "\n\n".join(dcp_texts.beta_switch_paragraphs())),
                     dcp_texts.light_help(),
                     dcp_texts.second_help(), dcp_texts.third_help(),
                     dcp_texts.table_help(), dcp_texts.converter_help(),
                     dcp_texts.route_help(), dcp_texts.libraw_help()):
        # "How it was checked" records the tools WE used; it sends nobody there.
        text = "\n\n".join(p for p in body.replace(allowed, "").split("\n\n")
                           if not p.startswith("How it was checked")).lower()
        for word in ("dcraw", "exiftool", "command line", "-r 1 1 1 1"):
            assert word not in text, (word, _t)
    # The one place a command appears is the macOS way to a NEWER LibRaw,
    # which only Homebrew or MacPorts offers (libraw.org's macOS zip holds
    # static libraries only, checked 2026-12-11): round 3 points to Homebrew's
    # library path, names the Terminal honestly, and offers DNG Converter to
    # anyone who would rather not use it.
    lib = dcp_texts.libraw_help()[1]
    assert lib.count("brew install libraw") == 1
    mac = lib[lib.index("• macOS"):lib.index("• Linux")]
    assert "static libraries" in mac
    assert "/opt/homebrew/opt/libraw/lib" in mac and "libraw_r.dylib" in mac
    assert "Terminal" in mac and "DNG Converter" in mac
    assert mac.index("Terminal") < mac.index("DNG Converter")
    for _t, body in (dcp_texts.format_help(), dcp_texts.camera_help()):
        assert "terminal" not in body.lower(), _t
    assert "raw file itself" in dcp_texts.format_help()[1]


# ---------------------------------------------------------------- LibRaw's C interface

def test_the_built_in_libraw_decodes_the_check_photo_exactly():
    out = lc.check_in_this_process(lc.builtin_library())
    assert out["ok"], out
    assert out["version"].startswith("0.")
    assert out["camera"] == "ChromIQ Test Camera"
    assert out["worst"] < 1e-3


def test_the_decode_is_linear_camera_native_and_not_white_balanced(tmp_path):
    dng = _dng(tmp_path, patch=40, light="A", camera="Canon EOS 5D")
    info = json.loads(dng.with_suffix(".json").read_text("utf-8"))
    # the test photo records its patches in 2 x 2 binned pixels
    img = lc.LibRaw.load(lc.builtin_library()).decode(dng, binned=True)
    got = _patch_means(img, info)
    want = np.array(info["rgb16"])
    assert np.abs(got - want).max() / 65535 < 2e-3
    # under light A the white patch is far from neutral in camera colours: no
    # white balance was applied
    white = got[18]
    assert white[0] / white[2] > 1.5


def test_a_clipped_white_stays_at_the_cameras_white_level(tmp_path):
    """adjust_maximum_thr 0: a clipped patch reads as clipped (65535), so the
    DCP fit leaves it out instead of taking it as a bright colour."""
    dng = _dng(tmp_path, patch=40, exposure=1.4)
    info = json.loads(dng.with_suffix(".json").read_text("utf-8"))
    img = lc.LibRaw.load(lc.builtin_library()).decode(dng, binned=True)
    white = _patch_means(img, info)[18]
    assert white.max() >= 0.985 * 65535
    from workflow import dcp_profile as dp
    rgb = _patch_means(img, info) / 65535.0
    xyz = np.array(info["xyz"])
    assert not dp._usable(rgb, xyz)[18]


def test_a_file_that_is_not_a_raw_photo_is_refused_in_words(tmp_path):
    bad = tmp_path / "IMG_0001.CR3"
    bad.write_bytes(b"this is not a raw photo at all" * 100)
    with pytest.raises(lc.LibRawError) as e:
        lc.LibRaw.load(lc.builtin_library()).decode(bad)
    assert e.value.code in ("unsupported", "unreadable")


# ---------------------------------------------------------------- the health check

def test_the_check_runs_in_a_separate_process_and_passes_a_good_library():
    out = lc.check_library(lc.builtin_library())
    assert out["ok"], out
    assert out["version"] == lc.LibRaw.load(lc.builtin_library()).version


@pytest.mark.skipif(not HOMEBREW_LIBRAW.exists(), reason="no Homebrew LibRaw")
def test_a_homebrew_libraw_passes_the_check():
    out = lc.check_library(HOMEBREW_LIBRAW)
    assert out["ok"], out


def test_a_broken_library_file_fails_the_check_without_harm(tmp_path):
    broken = tmp_path / ("libraw.dll" if sys.platform == "win32" else "libraw_r.dylib")
    broken.write_bytes(b"\x00garbage, not a library\x00" * 64)
    out = lc.check_library(broken)
    assert out["ok"] is False and "no-library" in out["error"]


def test_a_library_without_libraw_in_it_fails_the_check():
    other = {"darwin": "/usr/lib/libz.dylib", "linux": "libz.so.1"}.get(sys.platform)
    if other is None:
        pytest.skip("no stand-in library on this system")
    out = lc.check_library(other)
    assert out["ok"] is False and "libraw_version" in out["error"]


@pytest.mark.skipif(sys.platform == "win32", reason="the stand-ins are scripts")
def test_a_crash_or_a_hang_of_the_check_process_is_a_plain_failure(tmp_path, monkeypatch):
    """Real processes: one that dies by a signal, one that never ends (ended
    by the time limit, and at once by the window's Stop)."""
    import time
    # Death by SIGKILL, not SIGSEGV: a segfaulting process puts a crash report
    # and a "quit unexpectedly" window on the user's Mac at every run.
    crash = tmp_path / "crash"
    crash.write_text("#!/bin/sh\nkill -KILL $$\n", encoding="utf-8")
    hang = tmp_path / "hang"
    hang.write_text("#!/bin/sh\nexec sleep 60\n", encoding="utf-8")
    for f in (crash, hang):
        f.chmod(0o755)
    monkeypatch.setattr(lc.sys, "executable", str(crash))
    monkeypatch.setattr(lc.sys, "frozen", True, raising=False)
    out = lc.check_library("/some/libraw")
    assert out == {"ok": False, "error": "the check process ended with code -9"}
    monkeypatch.setattr(lc.sys, "executable", str(hang))
    t = time.monotonic()
    out = lc.check_library("/some/libraw", timeout_s=1)
    assert out["ok"] is False and "did not finish" in out["error"]
    assert time.monotonic() - t < 10
    t = time.monotonic()
    out = lc.check_library("/some/libraw", keep_going=lambda: False)
    assert out == {"ok": False, "error": "stopped"} and time.monotonic() - t < 10


def test_a_wrong_decode_fails_the_check(monkeypatch):
    """A library that loads and decodes, but wrongly (a development build with a
    bug): the patch values are compared with the ones the file was made from."""
    real = lc.LibRaw.decode
    monkeypatch.setattr(lc.LibRaw, "decode",
                        lambda self, p, **k: (real(self, p, **k) // 2).astype(np.uint16))
    out = lc.check_in_this_process(lc.builtin_library())
    assert out["ok"] is False and out["worst"] > 0.1


def test_the_check_is_wired_into_main_and_into_the_frozen_app():
    src = (ROOT / "main.py").read_text("utf-8")
    assert "CHROMIQ_LIBRAW_CHECK" in src and "run_check_if_asked" in src
    assert src.index("run_check_if_asked") < src.index("from PyQt6")
    # before logging: a check process writes nothing into the app's log
    assert src.index("run_check_if_asked") < src.index("configure_logging()")
    assert lc.CHECK_FILE.is_file() and lc.CHECK_EXPECTED.is_file()
    for spec in ("ChromIQ.spec", "ChromIQWin.spec", "ChromIQLinux.spec"):
        text = (ROOT / spec).read_text("utf-8")
        assert "('data/raw', 'data/raw')" in text, spec


# ---------------------------------------------------------------- the order of the routes

def test_the_built_in_libraw_reads_a_raw_photo_and_names_the_camera(tmp_path):
    dng = _dng(tmp_path, camera="Canon EOS 5D", patch=30)
    rr = rp.read_linear(dng, tmp_path / "out")
    assert rr.via == "libraw" and rr.camera == "Canon EOS 5D"
    assert rr.camera_from == "dng"
    assert rr.tiff == tmp_path / "out" / "chart-linear.tif"
    assert rr.libraw_version == lc.LibRaw.load(lc.builtin_library()).version
    import tifffile
    img = tifffile.imread(rr.tiff)
    assert img.dtype == np.uint16 and img.shape[2] == 3


@pytest.mark.skipif(not HOMEBREW_LIBRAW.exists(), reason="no Homebrew LibRaw")
def test_a_healthy_user_libraw_goes_first(tmp_path):
    dng = _dng(tmp_path)
    rr = rp.read_linear(dng, tmp_path, user_library=str(HOMEBREW_LIBRAW.parent))
    assert rr.via == "user-libraw" and not rr.user_library_problem
    assert rr.libraw_version == lc.LibRaw.load(HOMEBREW_LIBRAW).version


def test_a_broken_user_libraw_falls_back_to_the_built_in_one(tmp_path, caplog):
    dng = _dng(tmp_path)
    broken = tmp_path / "libraw_r.dylib"
    broken.write_bytes(b"nope" * 100)
    rr = rp.read_linear(dng, tmp_path, user_library=str(broken))
    assert rr.via == "libraw"
    assert "no-library" in rr.user_library_problem
    missing = rp.read_linear(dng, tmp_path, user_library=str(tmp_path / "gone"))
    assert missing.via == "libraw" and "not found" in missing.user_library_problem


def test_the_user_libraw_is_checked_once_per_file(tmp_path, monkeypatch):
    calls = []

    def fake_check(path, timeout_s=60, keep_going=None):
        calls.append(path)
        return {"ok": False, "error": "decoded wrongly"}
    monkeypatch.setattr(lc, "check_library", fake_check)
    lib = tmp_path / "libraw_r.dylib"
    lib.write_bytes(b"x" * 10)
    dng = _dng(tmp_path)
    for _ in range(3):
        assert rp.read_linear(dng, tmp_path, user_library=str(lib)).via == "libraw"
    assert len(calls) == 1
    os.utime(lib, ns=(1, 1))                   # a new file at the same place
    rp.read_linear(dng, tmp_path, user_library=str(lib))
    assert len(calls) == 2


def _fake_converter(tmp_path, dng: "Path | None") -> Path:
    """A stand-in for Adobe DNG Converter: records its arguments and copies
    ``dng`` to ``-d``/``-o`` (or writes nothing, like the real one on a
    failure)."""
    exe = tmp_path / "fake-dng-converter"
    exe.write_text(
        f"#!{sys.executable}\n"
        "import json, shutil, sys\n"
        "a = sys.argv[1:]\n"
        f"json.dump(a, open({str(tmp_path / 'argv.json')!r}, 'w'))\n"
        f"src = {str(dng) if dng else ''!r}\n"
        "if src:\n"
        "    shutil.copy(src, a[a.index('-d') + 1] + '/' + a[a.index('-o') + 1])\n",
        encoding="utf-8")
    exe.chmod(0o755)
    return exe


needs_posix = pytest.mark.skipif(sys.platform == "win32",
                                 reason="the stand-in converter is a script")


@needs_posix
def test_a_photo_libraw_refuses_goes_through_the_dng_converter(tmp_path):
    (tmp_path / "src").mkdir()
    good = _dng(tmp_path / "src", camera="Nikon Z 6_3")
    photo = tmp_path / "DSC_0001.NEF"
    photo.write_bytes(b"a raw format this LibRaw does not know" * 50)
    exe = _fake_converter(tmp_path, good)
    out = tmp_path / "out"
    rr = rp.read_linear(photo, out, converter=str(exe))
    assert rr.via == "dng-converter" and rr.camera == "Nikon Z 6_3"
    argv = json.loads((tmp_path / "argv.json").read_text("utf-8"))
    assert argv[:3] == ["-c", "-p0", "-dng1.4"]
    work = Path(argv[argv.index("-d") + 1])
    assert work != out and work.name.startswith("chromiq-dng-")
    assert not work.exists(), "its private folder is removed once read"
    assert argv[-1] == str(photo)
    assert not list(out.glob("*.dng"))
    assert rr.tiff == out / "DSC_0001-linear.tif"
    assert photo.read_bytes().startswith(b"a raw format")     # never changed


@needs_posix
def test_without_a_converter_the_refusal_names_both_ways(tmp_path, monkeypatch):
    monkeypatch.setattr(dc, "default_locations", lambda: [])
    photo = tmp_path / "DSC_0001.NEF"
    photo.write_bytes(b"a raw format this LibRaw does not know" * 50)
    with pytest.raises(rp.RawError) as e:
        rp.read_linear(photo, tmp_path)
    assert e.value.code == "unsupported" and e.value.version.startswith("0.")
    failing = _fake_converter(tmp_path, None)
    with pytest.raises(rp.RawError) as e:
        rp.read_linear(photo, tmp_path, converter=str(failing))
    assert e.value.code == "converter-failed"


@needs_posix
def test_dng_converter_first_and_its_fallback(tmp_path, monkeypatch):
    src = tmp_path / "src"
    src.mkdir()
    via_adobe = _dng(src, "adobe.dng", camera="Adobe Named Camera")
    photo = _dng(tmp_path, "photo.dng", camera="Canon EOS 5D")
    exe = _fake_converter(tmp_path, via_adobe)
    rr = rp.read_linear(photo, tmp_path / "o", converter=str(exe),
                        route=rp.ROUTE_CONVERTER_FIRST)
    assert rr.via == "dng-converter" and rr.camera == "Adobe Named Camera"
    # a converter that fails: LibRaw reads it directly, the converter runs once
    failing = _fake_converter(tmp_path, None)
    (tmp_path / "argv.json").unlink()
    rr = rp.read_linear(photo, tmp_path / "o", converter=str(failing),
                        route=rp.ROUTE_CONVERTER_FIRST)
    assert rr.via == "libraw" and rr.camera == "Canon EOS 5D"
    # LibRaw first (the default) never starts a converter for a photo it reads
    (tmp_path / "argv.json").unlink()
    assert rp.read_linear(photo, tmp_path / "o", converter=str(exe)).via == "libraw"
    assert not (tmp_path / "argv.json").exists()


def test_the_converter_is_found_in_its_usual_places(tmp_path, monkeypatch):
    app = tmp_path / "Adobe DNG Converter.app"
    exe = app / "Contents" / "MacOS" / "Adobe DNG Converter"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    assert dc.executable(app) == exe
    assert dc.executable(tmp_path) == exe            # the folder that holds it
    monkeypatch.setattr(dc, "default_locations", lambda: [app])
    assert dc.find("") == exe
    assert dc.find(str(tmp_path / "nothing here")) == exe
    monkeypatch.setattr(dc, "default_locations", lambda: [])
    assert dc.find("") is None
    win = tmp_path / "w" / "Adobe DNG Converter.exe"
    win.parent.mkdir()
    win.write_bytes(b"")
    assert dc.find(str(win)) == win


def test_linux_has_no_place_to_look_and_says_so():
    if sys.platform.startswith("linux"):
        assert dc.default_locations() == []
    assert "Linux" in dcp_texts.converter_help()[1]
    assert "Linux" in M.M_SCAN_RAW_UNSUPPORTED.body


# ---------------------------------------------------------------- the camera's name

def test_a_libraw_name_is_matched_to_adobes_spelling(tmp_path):
    from workflow import dcp_profile as dp
    adobe = tmp_path / "Adobe Standard"
    adobe.mkdir()
    (adobe / "x.dcp").write_bytes(dp.dcp_bytes(_a_fit(), "Nikon Z 6_3", "Adobe Standard"))

    class Lib:
        def camera(self, _p):
            return "Nikon", "Z6_3"
    name, where = rp.camera_name(tmp_path / "x.NEF", Lib(), adobe_dirs=(tmp_path,))
    assert (name, where) == ("Nikon Z 6_3", "adobe")

    class Other:
        def camera(self, _p):
            return "Leaf", "Aptus 75"
    assert rp.camera_name(tmp_path / "x.MOS", Other(), adobe_dirs=(tmp_path,)) == (
        "Leaf Aptus 75", "libraw")


def _a_fit():
    from workflow import dcp_profile as dp
    m = _maker()
    rgb = m.camera_rgb("D65")
    return dp.fit(rgb, m.lab_to_xyz(m.CC24_LAB), "D65")


# ---------------------------------------------------------------- the windows

class _FakeSettings:
    def __init__(self, tmp, **overrides):
        self._store = {**DEFAULTS, "custom_output_path": str(tmp), **overrides}
        self.written: list[str] = []

    def get(self, key, default=None):
        return self._store.get(key, default)

    def set(self, key, value):
        self.written.append(key)
        self._store[key] = value


def _scanner(settings):
    QApplication.instance() or QApplication([])
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    return ScannerProfileDialog(object(), settings)


def _read(dlg, path, limit_s: float = 60.0) -> None:
    """Pick ``path`` and wait, with the event loop running, until the raw
    photo's separate reading process has answered (round 3: the window never
    waits for it itself)."""
    import time
    dlg._use_scan(str(path))
    end = time.monotonic() + limit_s
    while dlg._raw_reading() and time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.01)
    QApplication.processEvents()
    assert not dlg._raw_reading(), "the reading process did not answer"


def _no_converter_in_the_process(monkeypatch):
    """The reading process is another process, so a monkeypatched
    dng_converter does not reach it: the job it is given leaves the
    converter out instead (as a crash of it would)."""
    from workflow import raw_read_job as job
    real = job.write_job

    def write_job(*a, skip=None, **k):
        return real(*a, skip={**(skip or {}), "dng-converter": "left out by the test"}, **k)
    monkeypatch.setattr(job, "write_job", write_job)


def test_beta_on_a_picked_raw_photo_is_read_and_names_the_camera(tmp_path):
    dng = _dng(tmp_path, "IMG_1.dng", camera="Canon EOS 5D", patch=30)
    dlg = _scanner(_FakeSettings(tmp_path, camera_profiles_beta=True))
    try:
        _read(dlg, dng)
        assert dlg._cur_shot()["path"] == dlg._convert_dir() / "IMG_1-linear.tif"  # never beside the photo (4.3.102)
        assert dlg._cur_shot()["source"] == dng
        assert dlg._dcp_camera.text() == "Canon EOS 5D"
        log = dlg._log.toPlainText()
        assert "Raw photo read: IMG_1.dng" in log and "LibRaw 0." in log
    finally:
        dlg.deleteLater()


def test_a_raw_photo_feeds_the_plain_icc_profile_and_the_type_info_says_matrix_only(tmp_path):
    """The requester's question on #223: the raw read is not only for a DCP.
    With "ICC profile" alone (the factory format) a raw photo is read linear
    all the same and the ICC is built from that TIFF like from any scan; the
    Profile type ⓘ then carries a note on "Matrix only" (colprof -am on an INPUT
    .ti3 writes "Curve is linear" tone curves, checked 2026-12-11)."""
    from workflow import dcp_profile as dp
    from workflow import dcp_texts as T
    dng = _dng(tmp_path, "IMG_1.dng", camera="Canon EOS 5D", patch=30)
    dlg = _scanner(_FakeSettings(tmp_path, camera_profiles_beta=True))
    try:
        assert dlg._dcp_format.currentData() == dp.FORMAT_ICC and not dlg._dcp_wanted()
        assert T.raw_ptype_note() not in dlg._ptype_tip.live_note()
        _read(dlg, dng)
        assert dlg._cur_shot()["path"] == dlg._convert_dir() / "IMG_1-linear.tif"  # never beside the photo (4.3.102)
        note = dlg._ptype_tip.live_note()
        assert note.startswith(T.raw_ptype_note())
        assert "Matrix only" in note and "linear" in note
        assert T.raw_ptype_note() in dlg._ptype_tip.dialog_body()
        # the ICC is built from the linear TIFF: that is the path the build reads
        src = __import__("inspect").getsource(type(dlg)._load_scan)
        assert 'self._cur_shot()["path"] = use' in src
        assert "self._load_scan(picked, rr.tiff, False, rr)" in __import__(
            "inspect").getsource(type(dlg)._raw_read_done)
        # printer mode: the note is not for an output profile
        dlg._select_scenario("printer")
        dlg._refresh()
        assert T.raw_ptype_note() not in dlg._ptype_tip.live_note()
    finally:
        dlg.deleteLater()


def test_beta_off_the_profile_type_info_has_no_raw_note(tmp_path):
    from workflow import dcp_texts as T
    dlg = _scanner(_FakeSettings(tmp_path))
    try:
        dlg._cur_shot()["source"] = tmp_path / "IMG_9.CR3"     # as if it were loaded
        dlg._refresh()
        assert T.raw_ptype_note() not in dlg._ptype_tip.live_note()
        assert not dlg._raw_photo_loaded()
    finally:
        dlg.deleteLater()


def test_the_raw_filter_lists_exactly_the_suffixes_chromiq_reads():
    import re
    from ui.dialogs import scanin_dialog as sd
    from workflow import raw_photo
    groups = re.findall(r"\(([^)]*)\)", sd._SCAN_FILTER_RAW)
    raw_only = {g.replace("*", "") for g in groups[1].split()}
    assert raw_only == set(raw_photo.RAW_SUFFIXES)
    assert raw_only <= {g.replace("*", "") for g in groups[0].split()}


def test_beta_off_a_raw_photo_is_not_read_and_the_picker_is_as_before(tmp_path):
    from ui.dialogs import scanin_dialog as sd
    dng = _dng(tmp_path, "IMG_1.dng")
    dlg = _scanner(_FakeSettings(tmp_path))
    try:
        dlg._use_scan(str(dng))
        assert not (tmp_path / "IMG_1-linear.tif").exists()
        assert "Raw photo read" not in dlg._log.toPlainText()
    finally:
        dlg.deleteLater()
    inspect = __import__("inspect")
    src = inspect.getsource(sd.ScannerProfileDialog._pick_scan)
    # the raw filter only while raw photos are read (the DCP Beta, or since
    # 4.3.107 the two camera printer scenarios, `_raw_reading_on`)
    assert "_raw_reading_on()" in src and "_SCAN_FILTER)" in src
    assert "dcp_beta_on" in inspect.getsource(
        sd.ScannerProfileDialog._raw_reading_on)


def test_an_unreadable_raw_photo_loads_nothing_and_shows_the_links(tmp_path, monkeypatch):
    from PyQt6.QtWidgets import QMessageBox
    _no_converter_in_the_process(monkeypatch)
    shown = []
    monkeypatch.setattr(QMessageBox, "exec", lambda box: shown.append(box) or 0)
    bad = tmp_path / "IMG_2.CR3"
    bad.write_bytes(b"not a raw photo" * 100)
    dlg = _scanner(_FakeSettings(tmp_path, camera_profiles_beta=True))
    try:
        before = dict(dlg._cur_shot())
        _read(dlg, bad)
        assert dlg._cur_shot() == before
        assert len(shown) == 1
        box = shown[0]
        # (the title is in the box's own text: macOS shows no title bar text)
        assert M.M_SCAN_RAW_UNSUPPORTED.render(file="x", version="x")[0] in box.text()
        assert f'href="{EXPECTED_LINKS["adobe"]}"' in box.informativeText()
        assert f'href="{EXPECTED_LINKS["libraw"]}"' in box.informativeText()
        labs = [lab for lab in box.findChildren(QLabel) if "href" in lab.text()]
        assert labs and all(lab.openExternalLinks() for lab in labs)
        assert EXPECTED_LINKS["adobe"] in dlg._log.toPlainText()
    finally:
        dlg.deleteLater()


def test_a_skipped_user_libraw_is_said_in_the_log(tmp_path):
    dng = _dng(tmp_path, "IMG_3.dng")
    broken = tmp_path / "libraw_r.dylib"
    broken.write_bytes(b"nope" * 64)
    dlg = _scanner(_FakeSettings(tmp_path, camera_profiles_beta=True,
                                 raw_libraw_path=str(broken)))
    try:
        _read(dlg, dng)
        log = dlg._log.toPlainText()
        assert M.M_SCAN_RAW_LIBRARY_SKIPPED.render(path="", problem="")[0] in log
        assert "Raw photo read" in log
    finally:
        dlg.deleteLater()


@needs_posix
def test_a_read_only_card_folder_falls_back_and_the_converter_runs_once(tmp_path):
    """Review finding 1 and 2: on a camera card the converter could not write
    its DNG beside the photo, and "DNG Converter first" ran it twice."""
    import os
    (tmp_path / "src").mkdir()
    good = _dng(tmp_path / "src", camera="Nikon Z 6_3")
    card = tmp_path / "card"
    card.mkdir()
    photo = card / "DSC_0002.NEF"
    photo.write_bytes(b"a raw format this LibRaw does not know" * 50)
    exe = tmp_path / "counting-converter"
    calls = tmp_path / "calls.txt"
    exe.write_text(
        f"#!{sys.executable}\n"
        "import shutil, sys\n"
        "a = sys.argv[1:]\n"
        f"open({str(calls)!r}, 'a', encoding='utf-8').write('x')\n"
        f"shutil.copy({str(good)!r}, a[a.index('-d') + 1] + '/' + a[a.index('-o') + 1])\n",
        encoding="utf-8")
    exe.chmod(0o755)
    scratch = tmp_path / "scratch"
    card.chmod(0o555)
    try:
        if os.access(card, os.W_OK):
            pytest.skip("this user can write a 555 folder (root)")
        for route in (rp.ROUTE_BUILTIN_FIRST, rp.ROUTE_CONVERTER_FIRST):
            calls.unlink(missing_ok=True)
            rr = rp.read_linear(photo, card, fallback_dirs=(scratch,),
                                converter=str(exe), route=route)
            assert rr.via == "dng-converter" and rr.tiff == scratch / "DSC_0002-linear.tif"
            assert calls.read_text(encoding="utf-8") == "x", route        # once, never twice
    finally:
        card.chmod(0o755)


def test_no_folder_can_be_written_is_said_as_such_not_as_a_damaged_photo(tmp_path, monkeypatch):
    """Review finding 7: a write failure must not read "may be damaged"."""
    import tifffile
    dng = _dng(tmp_path, "IMG_5.dng")

    def refuse(*_a, **_k):
        raise PermissionError("read-only")
    monkeypatch.setattr(tifffile, "imwrite", refuse)
    with pytest.raises(rp.RawError) as e:
        rp.read_linear(dng, tmp_path / "a", fallback_dirs=(tmp_path / "b",))
    assert e.value.code == "not-written"
    from PyQt6.QtWidgets import QMessageBox
    monkeypatch.undo()                       # the process writes for real
    monkeypatch.setattr(QMessageBox, "exec", lambda box: 0)
    card, scratch = tmp_path / "card", tmp_path / "scratch"
    card.mkdir()
    scratch.mkdir()
    photo = card / dng.name
    photo.write_bytes(dng.read_bytes())
    dlg = _scanner(_FakeSettings(tmp_path, camera_profiles_beta=True))
    monkeypatch.setattr(dlg, "_convert_dir", lambda: scratch)
    card.chmod(0o555)
    scratch.chmod(0o555)
    try:
        _read(dlg, photo)
        log = dlg._log.toPlainText()
        title, _b = M.M_SCAN_RAW_FAILED.render(file="IMG_5.dng", problem="x")
        assert title in log and "damaged" not in log
    finally:
        card.chmod(0o755)
        scratch.chmod(0o755)
        dlg.deleteLater()


def test_preferences_with_the_beta_off_loads_no_library(tmp_path, monkeypatch):
    """Review finding 3: opening Preferences with the Beta off must not load
    the bundled LibRaw or look for DNG Converter on the disk."""
    calls = []
    monkeypatch.setattr(lc.LibRaw, "load", classmethod(
        lambda cls, p: calls.append(("load", p)) or (_ for _ in ()).throw(RuntimeError)))
    monkeypatch.setattr(dc, "find", lambda *a: calls.append(("find", a)))
    monkeypatch.setattr(lc, "builtin_library", lambda: Path("/bundled/libraw_r.dylib"))
    s, dlg = _settings_dialog(tmp_path)
    try:
        assert calls == []
        dlg._camera_beta_check.setChecked(True)       # ticking it fills them in
        assert {c[0] for c in calls} == {"load", "find"}
    finally:
        dlg.deleteLater()


def _settings_dialog(tmp_path, **values):
    QApplication.instance() or QApplication([])
    from PyQt6.QtCore import QSettings
    from core.settings import AppSettings
    from ui.dialogs.settings_dialog import SettingsDialog
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    for k, v in values.items():
        s.set(k, v)
    return s, SettingsDialog(s, None)


def test_preferences_paths_rows_follow_the_beta_and_are_saved_only_with_it(tmp_path):
    s, dlg = _settings_dialog(tmp_path)
    try:
        assert dlg._raw_paths_group.isHidden()
        labels = {lab.text() for lab in dlg._raw_paths_group.findChildren(QLabel)}
        assert {dcp_texts.libraw_label(), dcp_texts.converter_label(),
                dcp_texts.route_label()} <= labels
        dlg._save_and_close()
        for key in ("raw_libraw_path", "dng_converter_path", "raw_reader_route"):
            assert not s._qs.contains(key), key
    finally:
        dlg.deleteLater()
    s, dlg = _settings_dialog(tmp_path / "b", camera_profiles_beta=True)
    try:
        assert not dlg._raw_paths_group.isHidden()
        dlg._camera_beta_check.setChecked(False)
        assert dlg._raw_paths_group.isHidden()
        dlg._camera_beta_check.setChecked(True)
        dlg._raw_libraw_edit.setText("/opt/x/libraw_r.dylib")
        dlg._raw_route_combo.setCurrentIndex(
            dlg._raw_route_combo.findData(rp.ROUTE_CONVERTER_FIRST))
        dlg._save_and_close()
        assert s.get("raw_libraw_path") == "/opt/x/libraw_r.dylib"
        assert s.get("raw_reader_route") == rp.ROUTE_CONVERTER_FIRST
        assert s.get("dng_converter_path") == ""
    finally:
        dlg.deleteLater()


# ---------------------------------------------------------------- the release build

def test_the_selftest_reports_the_bundled_libraw():
    from core.selftest import _libraw_field
    assert _libraw_field().startswith("libraw=0.")


def test_every_spec_bundles_the_libraw_and_its_licence():
    for spec in ("ChromIQ.spec", "ChromIQWin.spec", "ChromIQLinux.spec"):
        text = (ROOT / spec).read_text("utf-8")
        assert "rawpy" in text, spec
        assert "licenses/rawpy" in text or "_rawpy_licences" in text, spec
    req = (ROOT / "requirements.txt").read_text("utf-8")
    assert "rawpy" in req
    notices = (ROOT / "THIRD-PARTY-NOTICES.md").read_text("utf-8")
    assert "LibRaw" in notices and "LGPL" in notices
