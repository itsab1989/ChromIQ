"""4.3.100: Tools ▸ "Verify a profile (independent check)" told the user to
print the check chart THROUGH the profile.

The tool runs Argyll's profcheck (``workflow/profcheck_runner.py``), which
sends each patch's device values from the ``.ti3`` forward through the
profile and compares the answer with the measured colour. That only means
something when those device values reached the paper unchanged, i.e. the
chart was printed like a profiling chart, colour management off
(``docs/design/verification_printing_and_target.md`` §2b; Check & Refine
already warns, ``M_CM_PROFCHECK_CONVERTED``). A print made THROUGH a profile
is what "Verify against reference" compares.

These tests pin the words in every place that instructed the wrong print:
the dialog's description, its help, the measured-chart tip, and the file
guide's input line for this tool, in English and in all 13 catalogues.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
I18N = ROOT / "data" / "i18n"
LANGS = sorted(p.stem for p in I18N.glob("*.json"))

# What the old text said, in English: any of these is the bug.
WRONG_EN = (
    "printed through that profile",
    "through that profile and read back",
    "print it through the profile",
    "printed through the profile above",
    "print through the profile → measure",
)

# Per language: (a "like a profiling chart" fragment, a "colour management"
# fragment), taken from each catalogue's own terms for "profiling chart" and
# "Colour management" (stems, so grammatical case may differ).
RIGHT = {
    "de": ("profilierungs-chart", "farbmanagement"),
    "es": ("carta de perfilado", "gestión del color"),
    "fr": ("mire de profilage", "gestion des couleurs"),
    "it": ("grafico di profilazione", "gestione del colore"),
    "ja": ("プロファイリングチャート", "カラーマネジメント"),
    "nl": ("profileringskaart", "kleurbeheer"),
    "no": ("profileringskart", "fargestyring"),
    "pl": ("wzorzec profilowania", "zarządzan"),
    "pt": ("carta de perfilagem", "gestão de cores"),
    "ru": ("мишень профилирования", "управлени"),
    "sv": ("profileringsdiagram", "färghantering"),
    "uk": ("профілювання", "керуван"),
    "zh_CN": ("特性化色卡", "色彩管理"),
}

# Each language's old step 2 ("print it through the profile you want to
# test"), which must be gone from the catalogue.
WRONG_TR = {
    "de": "Drucke es durch das Profil, das du testen willst",
    "es": "Imprímela a través del perfil que quieres probar",
    "fr": "Imprime-la à travers le profil à tester",
    "it": "Stampalo attraverso il profilo da testare",
    "ja": "テストしたいプロファイルを通して印刷し",
    "nl": "Druk hem af via het profiel dat je wilt testen",
    "no": "Skriv det ut gjennom profilen du vil teste",
    "pl": "Wydrukuj go przez profil, który chcesz przetestować",
    "pt": "Imprima-a através do perfil que quer testar",
    "ru": "Напечатайте её через проверяемый профиль",
    "sv": "Skriv ut det genom profilen du vill testa",
    "uk": "Надрукуйте її через профіль, який хочете перевірити",
    "zh_CN": "通过要测试的配置文件打印它",
}


def _dialog():
    from ui.dialogs.tools_dialogs import VerifyProfileDialog
    return VerifyProfileDialog


def _tr_literals(path: Path, prefix: str) -> str:
    """The one tr("...") literal in *path* that starts with *prefix*."""
    import ast
    tree = ast.parse(path.read_text(encoding="utf-8"))
    hits = [n.args[0].value for n in ast.walk(tree)
            if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "tr"
            and n.args and isinstance(n.args[0], ast.Constant)
            and isinstance(n.args[0].value, str)
            and n.args[0].value.startswith(prefix)]
    assert len(hits) == 1, f"{path.name}: {len(hits)} tr() starting {prefix!r}"
    return hits[0]


def _tip_texts() -> tuple[str, str]:
    """The measured-chart tip (title, body), which must go through tr()."""
    td = ROOT / "ui" / "dialogs" / "tools_dialogs.py"
    return (_tr_literals(td, "Measured chart: use a fresh one"),
            _tr_literals(td, "A chart you printed the same way"))


def _file_guide_key() -> str:
    return _tr_literals(ROOT / "ui" / "file_guide.py",
                        "{name}.icc and the measurement of a separate chart")


def _english_texts() -> dict[str, str]:
    d = _dialog()
    title, body = _tip_texts()
    return {"DESCRIPTION": d.DESCRIPTION, "HELP": d.HELP,
            "tip title": title, "tip body": body,
            "file guide": _file_guide_key()}


def test_the_english_text_never_says_print_through_the_profile():
    for where, text in _english_texts().items():
        low = text.lower()
        for bad in WRONG_EN:
            assert bad not in low, f"{where} still says {bad!r}"


@pytest.mark.parametrize("where", ["DESCRIPTION", "HELP", "tip body",
                                   "file guide"])
def test_the_english_text_says_print_it_like_a_profiling_chart(where):
    text = _english_texts()[where].lower()
    assert "same way as a profiling chart" in text
    # The help (4.3.132) says it in the words of the Print Chart tab: nothing
    # to set on a Mac, the printer's own colour adjustment off on Windows.
    assert ("colour management off" in text
            or ("leave the colour settings as they are" in text
                and "colour adjustment off" in text))
    assert "no profile" in text


def test_the_help_explains_why_and_where():
    h = _dialog().HELP
    assert "Print Chart tab" in h and "Measure tab" in h
    assert "Why no profile when printing?" in h
    assert "the numbers would mean nothing" in h
    # Verification runs: the Colour row's button is "Raw — no profile".
    assert "choose “Raw”, with no profile, in the Colour row" in h
    # The tip does not tie Verify against reference to a through-print.
    assert ("If you want to compare a print with colour targets (for example "
            "values someone else gave you), use “Verify against reference”."
            in h)
    assert "printed a chart through a profile" not in h
    # The parts that were right are kept.
    assert "Why a separate chart?" in h
    assert "plain-language grade" in h


def test_no_em_dash_in_the_touched_strings():
    for where, text in _english_texts().items():
        assert "—" not in text, f"{where} has an em dash"


@pytest.mark.parametrize("lang", LANGS)
def test_every_translation_says_print_it_like_a_profiling_chart(lang):
    cat = json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
    prof, cm = RIGHT[lang]
    for where, key in _english_texts().items():
        assert key in cat, f"{lang}: no translation for {where}"
        val = cat[key]
        assert "—" not in val, f"{lang} {where}: em dash"
        if where in ("DESCRIPTION", "HELP", "tip body", "file guide"):
            low = val.lower()
            assert prof.lower() in low, f"{lang} {where}: no {prof!r}"
            assert cm.lower() in low, f"{lang} {where}: no {cm!r}"
    joined = "\n".join(v for v in cat.values() if isinstance(v, str))
    assert WRONG_TR[lang] not in joined, (
        f"{lang}: the old 'print it through the profile' step is still there")


# The old keys themselves (their opening words, unique in the catalogues).
OLD_KEYS = (
    "Check how accurate a finished profile really is by testing it against a "
    "chart it has never seen.\n\nPick your profile (.icc) and a measured "
    "chart (.ti3) that you printed through that profile",
    "{name}.icc and a verification {name}-verify.ti3 (the last step of a "
    "verification run: print through the profile",
)


def test_the_old_english_keys_are_gone_from_every_catalogue():
    for lang in LANGS:
        cat = json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
        for key in cat:
            assert "2. Print it through the profile you want to test" not in key
            for old in OLD_KEYS:
                assert not key.startswith(old), f"{lang}: stale key {old[:40]!r}"


# Each catalogue's own first part of the Colour row's button
# tr("Raw — no profile") (ui/tabs/tab_print.py), quoted in the help and the
# file guide line. Russian translates the button as "Без профиля" only.
RAW = {
    "de": "„Roh“", "es": "\"En bruto\"", "fr": "«\u00a0Brut\u00a0»", "it": "«Raw»",
    "ja": "「そのまま」", "nl": "‘Raw’", "no": "«Rå»", "pl": "„Surowy”",
    "pt": "«Em bruto»", "ru": "«Без профиля»", "sv": "\"Rått\"",
    "uk": "«Без перетворення»", "zh_CN": "「原样」",
}


@pytest.mark.parametrize("lang", LANGS)
def test_every_translation_quotes_its_own_raw_button(lang):
    cat = json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
    button = cat["Raw — no profile"]
    word = RAW[lang].strip("„“”«»‘’「」\" ").strip()
    assert button.startswith(word), (lang, button, word)
    for where in ("HELP", "file guide"):
        val = cat[_english_texts()[where]]
        assert RAW[lang] in val, f"{lang} {where}: does not quote {RAW[lang]}"


def test_the_english_quotes_raw_in_the_file_guide():
    assert _english_texts()["file guide"].endswith("printed with “Raw” (no profile)")


def test_the_dialog_shows_its_labels_and_tips_in_german(qapp):
    """The row labels and their (i) tips are tr() when the dialog is built,
    so a German UI shows them in German (they were English before)."""
    from core.i18n import current_language, set_language, tr
    from core.settings import AppSettings
    from PyQt6.QtWidgets import QLabel
    from ui.tooltip_button import TooltipButton
    english = _english_texts()
    de = json.loads((I18N / "de.json").read_text(encoding="utf-8"))
    before = current_language()
    try:
        set_language("de")
        assert tr(english["DESCRIPTION"]) == de[english["DESCRIPTION"]]

        class _Runner:
            is_running = False
            _settings = AppSettings()

        dlg = _dialog()(_Runner(), AppSettings())
        try:
            labels = {w.text() for w in dlg.findChildren(QLabel)}
            assert de["Profile to test (.icc):"] in labels
            assert de["Measured chart (.ti3):"] in labels
            assert "Profile to test (.icc):" not in labels
            assert "Measured chart (.ti3):" not in labels
            tips = {t._title: t.dialog_body() for t in
                    dlg.findChildren(TooltipButton)}
            assert tips[de["Profile to test"]].startswith(
                "Das ICC-Profil, dessen Genauigkeit")
            assert tips[de["Measured chart: use a fresh one"]] == \
                de[english["tip body"]]
            for title, body in tips.items():
                if title in (de["Profile to test"],
                             de["Measured chart: use a fresh one"]):
                    assert "—" not in body
        finally:
            dlg.deleteLater()
    finally:
        set_language(before)
