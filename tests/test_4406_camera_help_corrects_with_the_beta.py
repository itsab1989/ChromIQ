"""4.3.106: the scanner window's "Profiling a camera" help said "ChromIQ
corrects neither" (lens distortion, light fall-off) with the frame for camera
photos Beta on as well, while that Beta adds both corrections to this window
(4.3.105). The same contradiction workflow/dcp_texts.py::_photo_bullets fixed
in 4.3.105 (review A2), fixed the same way: a key of its own for the Beta-on
text (`CAMERA_HELP_FRAME_BETA`), so that with the Beta off `CAMERA_HELP` and
its 13 translations are byte for byte what 4.3.105 shipped.
"""
from __future__ import annotations

import hashlib
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import i18n                                     # noqa: E402
from workflow.camera_frame import support as cf           # noqa: E402

LANGUAGES = ("de", "es", "fr", "it", "ja", "nl", "no", "pl", "pt", "ru",
             "sv", "uk", "zh_CN")

#: sha256 of CAMERA_HELP as v4.3.105 shipped it (English source, and each
#: catalogue's translation of it), from `git show v4.3.105:...`.
SHIPPED_4405 = {
    "en": "340b184d6f254774d00bb3194d50284c346bf3257385a5a32d501166cc60224b",
    "de": "0fa0f0549688cf35db149427c896f6691c30294755512cf58bdd65519310414f",
    "es": "549741b72f0a9ab2b93cfc1fa0c347a171e941eeb4069ce3df10cea444540266",
    "fr": "f01385e5c1c869676f03d05110e9a6d311085bda0e4ab678bf3b5c1976645668",
    "it": "bcb6536a23160baa5ac60e0e35b29d4602ff7715b09303d56118a59b05319c20",
    "ja": "116f456e5e165845c766053f929e849f9aaa1db3a8851883317eeb30f4cb868d",
    "nl": "e73b17707c8a56c77c07bd80a2b31a89b70e6f71a237fbacc8343fba7d26c255",
    "no": "30e1361126de628e11afaf10d4acc9b8185f9947140696718895722a33f6cebe",
    "pl": "04614a64cb5a2c12786cd4f3930adc9af706022bad52feb899b3a21682459327",
    "pt": "e361725c9110871a56382946dd9106f564b23a2064ef36d56001fae98f5b59d9",
    "ru": "5378996a32099a80260280329c856b8a0ab72db76b359310397d58c982e0d380",
    "sv": "658a8bdf0eaea15d01649d2e534dfc7c7325c0e9b21618bfc68e1e119ba609c1",
    "uk": "dcaa0a7c4aa0050996707bfa8ea248fdef520f3d127b709136e680760bf5d788",
    "zh_CN": "21520509b1bf2fb9647dc3521e88e718334dd66b5d6d03f4d6393c388e979010",
}

#: The "corrects neither" claim as each language's 4.3.105 text words it.
CORRECTS_NEITHER = {
    "en": "ChromIQ corrects neither",
    "de": "ChromIQ korrigiert beides nicht",
    "es": "ChromIQ no corrige ninguna",
    "fr": "ChromIQ ne corrige ni l'un ni l'autre",
    "it": "ChromIQ non corregge né l'una né l'altra",
    "ja": "ChromIQ はどちらも補正しません",
    "nl": "ChromIQ corrigeert geen van beide",
    "no": "ChromIQ korrigerer ingen av delene",
    "pl": "ChromIQ nie koryguje ani jednego",
    "pt": "o ChromIQ não corrige nenhuma",
    "ru": "ChromIQ не исправляет ни то, ни другое",
    "sv": "ChromIQ korrigerar ingetdera",
    "uk": "ChromIQ не виправляє ні того, ні іншого",
    "zh_CN": "ChromIQ 对这两者都不校正",
}


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


@pytest.fixture
def beta_on():
    cf.set_enabled_for_this_process(True)
    yield
    cf.set_enabled_for_this_process(None)


@pytest.fixture
def beta_off():
    cf.set_enabled_for_this_process(False)
    yield
    cf.set_enabled_for_this_process(None)


@pytest.fixture
def language():
    previous = i18n.current_language()
    yield i18n.set_language
    i18n.set_language(previous)


def test_beta_off_the_camera_help_is_the_4405_text(beta_off):
    from ui.dialogs import scanin_dialog as sd
    assert _sha(sd.CAMERA_HELP) == SHIPPED_4405["en"]
    assert sd._camera_help() == sd.CAMERA_HELP
    assert CORRECTS_NEITHER["en"] in sd._camera_help()


@pytest.mark.parametrize("lang", LANGUAGES)
def test_beta_off_every_translation_is_the_4405_text(lang, language):
    from ui.dialogs import scanin_dialog as sd
    language(lang)
    assert i18n.current_language() == lang
    text = i18n.tr(sd.CAMERA_HELP)
    assert text != sd.CAMERA_HELP, f"{lang}: no translation"
    assert _sha(text) == SHIPPED_4405[lang]
    assert CORRECTS_NEITHER[lang] in text


def test_beta_on_the_camera_help_says_this_window_corrects_both(beta_on):
    from ui.dialogs import scanin_dialog as sd
    on = sd._camera_help()
    assert on.startswith(sd.CAMERA_HELP_FRAME_BETA)
    assert sd.CAMERA_HELP not in on
    assert "corrects neither" not in on
    assert "This window can correct both" in on
    # the rows by the names they carry in the window
    from workflow import fall_off, lens_window
    assert "“" + lens_window.help_text()[0] + "”" in on
    assert "“" + fall_off.help_text()[0] + "”" in on
    # every way the two rows offer, and the raw-only ones said as such
    assert "chart's own rows of patches" in on
    assert "plain white sheet" in on
    assert "frame for camera photos and centre cross" in on
    assert on.count("for a raw photo") == 2
    assert "well in the middle of the picture is still best" in on
    assert "—" not in sd.CAMERA_HELP_FRAME_BETA


def test_beta_on_only_the_lens_sentence_changed():
    """The rest of the Beta-on text is the old one, word for word."""
    from ui.dialogs import scanin_dialog as sd
    old_head, old_tail = sd.CAMERA_HELP.split(
        "A lens darkens the picture", 1)
    new_head, new_tail = sd.CAMERA_HELP_FRAME_BETA.split(
        "A lens darkens the picture", 1)
    assert old_head == new_head
    keep = " On a ChromIQ chart with a frame for camera photos"
    assert old_tail.split(keep, 1)[1] == new_tail.split(keep, 1)[1]


@pytest.mark.parametrize("lang", LANGUAGES)
def test_beta_on_no_translation_says_corrects_neither(lang, language):
    from ui.dialogs import scanin_dialog as sd
    language(lang)
    text = i18n.tr(sd.CAMERA_HELP_FRAME_BETA)
    assert text != sd.CAMERA_HELP_FRAME_BETA, f"{lang}: no translation"
    assert CORRECTS_NEITHER[lang] not in text
    assert "ⓘ" in text and "—" not in text
    from workflow import fall_off, lens_window
    assert lens_window.help_text()[0] in text
    assert fall_off.help_text()[0] in text


def test_the_window_help_follows_the_beta(qapp, tmp_path, beta_on):
    from PyQt6.QtCore import QSettings
    from core.settings import AppSettings
    from ui.dialogs import scanin_dialog as sd

    class _Runner:
        is_running = False

    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "t.ini"), QSettings.Format.IniFormat)
    d = sd.ScannerProfileDialog(_Runner(), s)
    try:
        assert sd.CAMERA_HELP_FRAME_BETA in d.HELP
        assert "corrects neither" not in d.HELP
    finally:
        d.deleteLater()
    cf.set_enabled_for_this_process(False)
    d = sd.ScannerProfileDialog(_Runner(), s)
    try:
        assert sd.CAMERA_HELP in d.HELP
        assert sd.CAMERA_HELP_FRAME_BETA not in d.HELP
    finally:
        d.deleteLater()
