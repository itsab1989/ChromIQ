"""The text findings of the review of the #223 guide pictures (2026-12-12)
stay fixed: Qt's own file dialog label, the masthead tagline, French
typography and terminology, the decimals of the DCP line, one spelling of
"raw" and of the quotes round the printer-dialog option."""
import json
import re
from pathlib import Path

import pytest

from core import i18n

ROOT = Path(__file__).resolve().parents[1]
FR = json.loads((ROOT / "data" / "i18n" / "fr.json").read_text("utf-8"))


@pytest.fixture(autouse=True)
def _english_again():
    yield
    i18n.set_language("en")


def test_the_file_dialog_names_its_type_box_in_french(qapp):
    """Qt 6's qtbase_fr.qm has "Files of type:" but not "Files of &type:",
    the form QFileDialog asks for, so the label read English beside French
    ones. The gap translator answers it from the plain form."""
    from PyQt6.QtCore import QCoreApplication
    i18n.set_language("fr")
    i18n.install_qt_translator(qapp)
    try:
        got = QCoreApplication.translate("QFileDialog", "Files of &type:")
        assert got.replace("&", "").startswith("Fichiers de type")
        # a string qtbase has itself is untouched
        assert QCoreApplication.translate(
            "QFileDialog", "File &name:").replace("&", "").startswith("Nom")
    finally:
        i18n.remove_qt_translators(qapp)


def test_the_masthead_tagline_stays_the_word_mark():
    """Review A6 asked for the masthead tag in the UI language. It is not
    translated on purpose: it is set in the logo's letterforms and a longer
    word does not fit the mark (scripts/i18n_extract.py exemption)."""
    src = (ROOT / "ui" / "masthead_header.py").read_text(encoding="utf-8")
    assert 'horizontalAdvance("PRINTER PROFILING")' in src
    assert 'p.drawText(18, base, "PRINTER PROFILING")' in src


def test_french_never_breaks_a_line_before_its_punctuation():
    """A plain space before ; : ! ? or inside « » lets a line start with the
    sign ("(au moins 1 h" | "; 24 h"). French keeps a no-break space there."""
    # a list of the characters a file name may not hold is a list, not
    # punctuation: "/ \\ : * ? ..." keeps its plain spaces
    bad = [v for v in FR.values() if isinstance(v, str)
           and (re.search(r"(?<=\S) [;:!?](?:\s|$)",
                          v.replace('\\ : * ?', ''))
                or "« " in v or re.search(r"(?<=\S) »", v))]
    assert not bad, bad[:3]


def test_french_calls_the_chart_a_mire():
    """The app's French word is "mire"; i1Profiler's own "Charte test"
    (its "Test Chart" screen and file) is the only charte."""
    bad = [v for v in FR.values() if isinstance(v, str)
           and re.search(r"\b[Cc]hartes?\b(?! test)", v)]
    assert not bad, bad[:3]


def test_french_has_one_apostrophe():
    bad = [v for v in FR.values() if isinstance(v, str)
           and re.search(r"(?<=\w)’(?=\w)", v.replace("Don’t", ""))]
    assert not bad, bad[:3]


def test_the_dcp_line_writes_decimals_in_the_language():
    src = (ROOT / "ui" / "dialogs" / "scanin_dialog.py").read_text("utf-8")
    # one render for the two DCP saved lines (with and without the Install
    # DCP button, 4.3.105 review B8)
    i = src.index("title, body = saved.render(")
    call = src[i:src.index(")\n", src.index("max=", i)) + 1]
    assert "locale_decimal" in call and 'mean=f"' not in call


def test_raw_is_spelt_one_way_in_the_preferences_label():
    from workflow import dcp_texts
    assert dcp_texts.libraw_label() == "Raw library (LibRaw):"


def test_the_printer_dialog_option_is_quoted_with_curly_quotes():
    src = (ROOT / "ui" / "tabs" / "tab_print.py").read_text("utf-8")
    assert 'Untick \\"Use' not in src
