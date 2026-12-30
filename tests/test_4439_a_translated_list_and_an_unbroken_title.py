"""4.3.139: the instrument lists translate the words in brackets, and a title
that has room stands on one line in every language."""
from __future__ import annotations

import pytest

LANGS = ["en", "de", "es", "fr", "it", "ja", "nl", "no", "pl", "pt", "ru",
         "sv", "uk", "zh_CN"]


@pytest.fixture
def language():
    from core import i18n
    before = i18n.current_language()
    yield i18n.set_language
    i18n.set_language(before)


@pytest.mark.parametrize("code", LANGS)
def test_the_layout_lists_say_what_manuals_list_says(language, code):
    import yaml
    from pathlib import Path

    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    language(code)
    data = Path(__file__).resolve().parent.parent / "data"
    if code == "en":
        doc = yaml.safe_load((data / "parameters.yaml").read_text("utf-8"))
        want = next(e for e in doc["parameters"]["printtarg"]
                    if e["flag"] == "-i")["labels"]
    else:
        doc = yaml.safe_load((data / f"i18n/parameters.{code}.yaml")
                             .read_text("utf-8"))
        want = doc["parameters"]["printtarg"]["-i"]["labels"]
    got = dict(LayoutOptionsPanel.instruments())
    assert got["CR30"] in want and got["SS"] in want
    assert got["i1"] == "i1Pro / i1Pro 2 / i1Pro 3"


@pytest.mark.parametrize("code", LANGS)
def test_the_report_windows_title_is_one_line(qapp, language, code):
    from PyQt6.QtWidgets import QVBoxLayout, QWidget

    from core.i18n import tr
    from ui.tab_header import dialog_masthead
    language(code)
    w = QWidget()
    try:
        out = QVBoxLayout(w)
        head, header, _stripe = dialog_masthead(
            w, tr("MEASUREMENT · REPORT"), tr("Measurement Report"),
            tooltip_title="t", tooltip_body="b")
        out.addLayout(head)
        w.resize(900, 200)
        w.show()
        qapp.processEvents()
        label = header._title_lbl
        inner = label.contentsRect().width()
        assert inner >= label.fontMetrics().horizontalAdvance(label.text())
        assert label.heightForWidth(label.width()) \
            < 2 * label.fontMetrics().height()
    finally:
        w.close()
        w.deleteLater()
