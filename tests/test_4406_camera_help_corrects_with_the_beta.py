"""4.3.106: the scanner window's "Profiling a camera" help said "ChromIQ
corrects neither" (lens distortion, light fall-off) with the frame for camera
photos Beta on as well, while that Beta adds both corrections to this window
(4.3.105). The same contradiction workflow/dcp_texts.py::_photo_bullets fixed
in 4.3.105 (review A2), fixed the same way: a key of its own for the Beta-on
text (`CAMERA_HELP_FRAME_BETA`), so that with the Beta off `CAMERA_HELP` and
its 13 translations are byte for byte what 4.3.105 shipped.

And SHORT (Basti, 2026-12-13): with the frame Beta on, the camera section of
the window's ⓘ and the ⓘ of Profile format (workflow/dcp_texts.py) are about
a third of what they were, the rest is in docs/guides/camera-profiles.md, and
each carries the guides link once. What must stay in the app: a linear
photo or TIFF in the camera's own colours, and the white balance rule.
With the Beta off, the Profile format ⓘ and the window's ⓘ are byte for byte
what release/4406 had before this change (3e219fca2), in every language.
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
#: Translations only, re-pinned for 4.3.131, where labels and address were made
#: uniform in every language (the English did not change): SHIPPED_4405 pl; FORMAT_HELP_OFF es, fr, ja, nl, pl, zh_CN; WELCOME_NOTE_OFF pl.
SHIPPED_4405 = {
    "en": "340b184d6f254774d00bb3194d50284c346bf3257385a5a32d501166cc60224b",
    "de": "0fa0f0549688cf35db149427c896f6691c30294755512cf58bdd65519310414f",
    "es": "549741b72f0a9ab2b93cfc1fa0c347a171e941eeb4069ce3df10cea444540266",
    "fr": "f01385e5c1c869676f03d05110e9a6d311085bda0e4ab678bf3b5c1976645668",
    "it": "bcb6536a23160baa5ac60e0e35b29d4602ff7715b09303d56118a59b05319c20",
    "ja": "116f456e5e165845c766053f929e849f9aaa1db3a8851883317eeb30f4cb868d",
    "nl": "e73b17707c8a56c77c07bd80a2b31a89b70e6f71a237fbacc8343fba7d26c255",
    "no": "30e1361126de628e11afaf10d4acc9b8185f9947140696718895722a33f6cebe",
    "pl": "cd59ed00647d68f0468ccf9a20d4ee9f61c5787a96618dc743f2eb846f855654",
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


#: sha256 of dcp_texts.format_help() (title, NUL, body) with the frame Beta
#: off, per language, on release/4406 before this change (3e219fca2).
FORMAT_HELP_OFF = {
    "en": "ffd900ad302ecf1eaba054ce7f8f0a49d2039d01720bbd367683200b82962592",
    "de": "023985b4c869026757feb940b5407e2ddfb4606bb3bee2cb9248522f04b129ef",
    "es": "3b10e4583917f414734f6540c1d27ef37fcb2669a48a1e884144382686991061",
    "fr": "f8625a6f4a8afc6cc3815e9046bc8abb5380d3e341b426c8ad9f20f57bbf5de4",
    "it": "0f7f448a614bf76db4e7916b1cb4a5a30a0779f9f61454505264ad7fbfbbd109",
    "ja": "4809f4adb1e16d2145d13be6ca16aa30ab21bb2e0a425a45c91831f7ffc383bb",
    "nl": "4f48f46950644311eca5439a55c1141d8bd830773bc539404f61fd74287bc9ff",
    "no": "62fad3b318fd8f8f157ba289112557e919cfaa95a934d037f2cd88c95d043a42",
    "pl": "9bbec9fbfedefa05dfce4667848cf0614b4415a26089adbf66c16f34e00d9de5",
    "pt": "ccd67908fa18b2da3b3cbf12d7bef34539cc77edee00e047af3f103dfeb522ce",
    "ru": "a5eef90fee6c6eb40e60ac86aaa6b11544d29854a8c0407d0735c1355301d987",
    "sv": "65978b5eb1ed3a753217f6bfc1fafdd3668addb1fc733ff4dc493c79a3a5b52d",
    "uk": "199c10dec4de4510fa8c6882f934bde32cc33880d1b76ef49dce5a122df9e6cc",
    "zh_CN": "ea1b8418d323c642598dc4870a7c0b4fd4967665a203539c9ceca5d685b4d4c2",
}

#: sha256 of ScannerProfileDialog.HELP (the class's text, the one shown with
#: the frame Beta off), English, on 3e219fca2. Re-pinned for 4.3.109: its
#: "Three steps" now name "Create profile using:" first and the usage
#: scenario second, as the window does (Knut's forum feedback, approved by
#: Basti on 2026-12-14); `test_4409_scanin_source_first.py` pins the order.
WINDOW_HELP_OFF_EN = (
    "836c74d0bf6208729c76db96667d6e0f3739477d87fa1d49807c6795325697ae")

#: The English characters of the shortened Beta-on texts before this change
#: (camera section with both Betas on, and the Profile format ⓘ without its
#: raw-program part, which was already short).
LONG_BEFORE = 7311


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


class _DcpOn:
    """Settings with the DCP camera profiles Beta on."""

    def get(self, key, default=None):
        return True if key == "camera_profiles_beta" else default


def _links(text: str) -> list:
    import re
    return re.findall(r"<(https?://[^>]+)>", text)


def test_beta_on_the_camera_help_is_short_and_true(beta_on):
    from ui.dialogs import scanin_dialog as sd
    from workflow import dcp_profile, dcp_texts, fall_off, lens_window
    assert dcp_profile.dcp_beta_on(_DcpOn())
    on = sd._camera_help(_DcpOn())
    assert on.startswith(sd.CAMERA_HELP_FRAME_BETA)
    assert sd.CAMERA_HELP not in on
    assert "corrects neither" not in on and "does not correct" not in on
    # the two rows by the names they carry in the window, and "still best"
    assert "“" + lens_window.help_text()[0] + "”" in on
    assert "“" + fall_off.help_text()[0] + "”" in on
    assert "even out the light toward the corners" in on
    assert "well-centred chart is still best" in on
    # what must stay (Basti, 2026-12-13): convert linear, and the white
    # balance rule for a TIFF and for a raw file
    assert "best linear (no tone curve)" in on
    assert "a TIFF you make yourself takes its white balance into the profile" in on
    assert "grey or white card" in on
    assert ("A raw file picked here is read without white balance, linear "
            "and in the camera's own colours; only the preview is balanced"
            ) in on
    # the light check and the small target
    assert "the log says how even the light was" in on
    # the two photos compared with each other, not the white with 255
    assert "180°" in on
    assert "the two photos should differ by no more than 3 (of 255)" in on
    # the guides link, once, at the end
    assert _links(on) == [dcp_texts.GUIDES_URL]
    assert on.rstrip().endswith(f"<{dcp_texts.GUIDES_URL}>")
    assert "—" not in on


def test_beta_on_without_the_dcp_beta_no_raw_file_tip(beta_on):
    """Without the DCP Beta a raw file cannot be picked: no tip about it."""
    from ui.dialogs import scanin_dialog as sd
    on = sd._camera_help(None)
    assert sd.RAW_WHITE_BALANCE_TIP not in on
    assert sd.WHITE_BALANCE_TIP in on


def test_beta_on_the_format_help_is_short_and_true(beta_on):
    from workflow import dcp_texts
    title, body = dcp_texts.format_help()
    assert "corrects neither" not in body and "does not correct" not in body
    assert "even out the light toward the corners" in body
    # rule 2: linear, in the camera's own colours; the raw file without white
    # balance, only the preview balanced; a TIFF that is not white balanced
    assert ("ChromIQ reads the raw file linear, in the camera's own colours "
            "and without white balance (only the preview is balanced)") in body
    assert "“Light on the target”" in body
    assert "grey patches from dark to light" in body
    assert ("16-bit, linear (no tone curve), in the camera's own colours and "
            "not white balanced") in body
    # a photo that is not linear gets no DCP: said, as the warning it is
    assert "If it is not, it writes no DCP and says why in the log" in body
    assert "named after the Profile description" in body
    assert body.endswith(dcp_texts.programs_help())
    assert _links(body) == [dcp_texts.GUIDES_URL]
    assert body.rstrip().endswith(f"<{dcp_texts.GUIDES_URL}>")


def test_beta_on_the_texts_are_about_a_third(beta_on):
    from ui.dialogs import scanin_dialog as sd
    from workflow import dcp_texts
    cam = sd._camera_help(_DcpOn())
    cam = cam[:cam.rindex("\n\n")]                # the link line aside
    rest = dcp_texts.format_help()[1].replace(dcp_texts.programs_help(), "")
    assert len(cam) + len(rest) <= 0.4 * LONG_BEFORE


@pytest.mark.parametrize("lang", ("en",) + LANGUAGES)
def test_beta_off_the_format_help_is_byte_identical(lang, language,
                                                    beta_off):
    from workflow import dcp_texts
    language(lang)
    title, body = dcp_texts.format_help()
    assert _sha(title + "\0" + body) == FORMAT_HELP_OFF[lang]


def test_beta_off_the_window_help_is_byte_identical(beta_off):
    from ui.dialogs import scanin_dialog as sd
    assert _sha(sd.ScannerProfileDialog.HELP) == WINDOW_HELP_OFF_EN


@pytest.mark.parametrize("lang", LANGUAGES)
def test_beta_on_every_language_has_the_short_texts(lang, language):
    from ui.dialogs import scanin_dialog as sd
    from workflow import dcp_texts, fall_off, lens_window
    language(lang)
    for src in (sd.CAMERA_HELP_FRAME_BETA, sd.WHITE_BALANCE_TIP,
                sd.RAW_WHITE_BALANCE_TIP, sd.SMALL_TARGET_TIP):
        text = i18n.tr(src)
        assert text != src, f"{lang}: no translation"
        assert CORRECTS_NEITHER[lang] not in text
        assert "—" not in text
    cam = i18n.tr(sd.CAMERA_HELP_FRAME_BETA)
    assert lens_window.help_text()[0] in cam
    assert fall_off.help_text()[0] in cam
    cf.set_enabled_for_this_process(True)
    try:
        body = dcp_texts.format_help()[1]
    finally:
        cf.set_enabled_for_this_process(None)
    assert _links(body) == [dcp_texts.GUIDES_URL]
    assert sd._guides_line().count(dcp_texts.GUIDES_URL) == 1
    assert "—" not in body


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


# ------------------------------------------- the welcome guide's camera note
#: sha256 of the help card's "Photographing the target, for a camera profile"
#: note (heading, NUL, body) with the frame Beta off, per language, on
#: release/4406 before this change (3e219fca2), when it was a fixed tuple.
WELCOME_NOTE_OFF = {
    "en": "d9ac6a94495e987701e2f45c269ca2b57c9b4679d2a0b58e65eb58eac63eb56e",
    "de": "6985954d944bf5236f4cd46f1be7232fc14b5f292bc9047f8eac301a850e95a8",
    "es": "2c658feac14ea02cde155455734b38f1d6b04ed5bb6cbd47cbb8a90463a2a7fa",
    "fr": "bd96ce891478583442ab21be9e5a9c379fab29774c0888f279ffb471551dd933",
    "it": "72a0410c99a8e16fe9867d9d09fe8fb59cd52a3bdd2bfd563e6ee6a81d5e9ee1",
    "ja": "6e285129cd590cae2afe436da478d9a19eb4eb73b38fe6e33844d5a796dba103",
    "nl": "39f09910de287e5831578f6b011649841b2a374fdbba9c8a6e12c27fd6a59744",
    "no": "7d2ecd015de8f65ebbffbb7fcf4b4073a48bfa2acc06ead26cd137824c25512c",
    "pl": "495bfaed0f8d3b599d58fba6a487c39c652e2d335f3b0d7a488575758ca671d6",
    "pt": "3d9dfe5096f2720d533499620ea39861d585a47c8822c43428760da4f77a1f09",
    "ru": "36e4c9cf535a2e00d38a6b22b0aa130526ac4a17d18fd4270907883942834a0b",
    "sv": "7deaa091f0a7a440a8e3354082f18531bf1096990adce97c5f88a6d7867c3d6c",
    "uk": "b963400b04d38da84a4f0f6873e14ab0e56b9505ce1038f0c949bfb76e66c3f1",
    "zh_CN": "596fb96c29bfd819d353a3ff649e6afadab0ee197fe5cd4619ca7af3159e8396",
}

#: The welcome note's "does not correct" clause as each language words it.
WELCOME_DOES_NOT_CORRECT = {
    "en": "ChromIQ does not correct that",
    "de": "ChromIQ korrigiert das nicht",
    "es": "ChromIQ no lo corrige",
    "fr": "ChromIQ ne le corrige pas",
    "it": "ChromIQ non lo corregge",
    "ja": "ChromIQ はそれを補正しません",
    "nl": "ChromIQ corrigeert dat niet",
    "no": "ChromIQ korrigerer ikke det",
    "pl": "ChromIQ tego nie koryguje",
    "pt": "o ChromIQ não corrige isso",
    "ru": "ChromIQ этого не исправляет",
    "sv": "ChromIQ korrigerar inte det",
    "uk": "ChromIQ цього не виправляє",
    "zh_CN": "ChromIQ 不会校正这一点",
}


def _welcome_note():
    """The scanner card's second note of the capture step, as the window
    reads it (live notes resolved)."""
    from ui.dialogs import welcome_dialog as w
    card = next(wf for wf in w.WORKFLOWS if wf["key"] == "scanner_profile")
    head = i18n.tr("Photographing the target, for a camera profile")
    found = [n for st in card["steps"] if len(st) > 3 for n in st[3]
             if n[0] == head]
    assert len(found) == 1, "the camera note is gone"
    return found[0]


@pytest.mark.parametrize("lang", ("en",) + LANGUAGES)
def test_beta_off_the_welcome_note_is_byte_identical(lang, language,
                                                     beta_off):
    language(lang)
    head, body = _welcome_note()
    assert _sha(head + "\0" + body) == WELCOME_NOTE_OFF[lang]
    assert WELCOME_DOES_NOT_CORRECT[lang] in body


@pytest.mark.parametrize("lang", ("en",) + LANGUAGES)
def test_beta_on_the_welcome_note_says_the_window_can_correct(lang, language,
                                                              beta_on):
    from workflow import fall_off, lens_window
    language(lang)
    head, body = _welcome_note()
    assert WELCOME_DOES_NOT_CORRECT[lang] not in body
    assert CORRECTS_NEITHER[lang] not in body
    assert lens_window.help_text()[0] in body
    assert fall_off.help_text()[0] in body
    assert i18n.tr("Build profile with scanner or camera") in body
    assert "—" not in body
    if lang == "en":
        assert "can straighten the photo and even out the light" in body
        assert "well-centred target is still best" in body
