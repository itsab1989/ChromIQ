"""4.3.130: the (i) of "Each patch shows" says where the expected colour comes
from (agreed by the owner, 25 Dec 2026), in Guided and Manual, in every language."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
LANGS = sorted(p.stem for p in (ROOT / "data" / "i18n").glob("*.json"))


def test_both_pages_carry_the_two_paragraphs(qapp):
    from core.argyll_runner import ArgyllRunner
    from tests.test_182_strip_read_twice import _Settings
    from ui.tabs.tab_measure import TabMeasure
    from ui.tooltip_button import TooltipButton
    s = _Settings()
    tab = TabMeasure(ArgyllRunner(s), s)
    try:
        tips = [b for b in tab.findChildren(TooltipButton) if b._title == "What each patch shows"]
        assert len(tips) == 2
        for b in tips:
            text = b._body
            assert "“As on paper”" in text and "“Device values”" in text and "{" not in text
            assert "never goes into the profile you build" in text
            assert "keep their expected colour" not in text      # they keep the chart page
    finally:
        tab.deleteLater()


@pytest.mark.parametrize("code", LANGS)
def test_every_language_names_the_icon_as_the_preview_does(code):
    from ui.tabs.tab_measure import EXPECTED_HELP_PAGE, EXPECTED_HELP_SOURCE
    cat = json.loads((ROOT / "data" / "i18n" / f"{code}.json").read_text(encoding="utf-8"))
    page = cat[EXPECTED_HELP_PAGE]
    assert "{paper}" in page and "{device}" in page
    assert "sRGB" in cat[EXPECTED_HELP_SOURCE] and "ChromIQ" in cat[EXPECTED_HELP_SOURCE]


def test_the_estimate_reads_an_rgb_chart_as_srgb():
    """What the help says, against the model it names (targen's own)."""
    from workflow.i1profiler_import import srgb_to_xyz
    from workflow.patch_flags import targen_estimate_xyz
    for rgb in ((100, 0, 0), (20, 60, 90), (100, 100, 100)):
        ours = [v / 100 for v in srgb_to_xyz(*rgb)]
        # the same sRGB colour plus 1 % light
        assert targen_estimate_xyz(rgb) == pytest.approx([v * 0.99 + 0.01 for v in ours], abs=0.002)
