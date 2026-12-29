"""Every in-app link carries its window's colour, never Qt's default blue.

Basti, 2026-12-13: the usage scenario's "Use the scenario's settings again"
link came out in the palette's link blue, a colour no other link in ChromIQ
has. A link takes its window's accent (Preferences' "Website", the Profile
run list's "click here"); in Neutral it is main ink, and always underlined so
it is never told apart by hue only. `ui.theme.colour_links` does it after
`tr()`, so no catalogue key changes.
"""
from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication                         # noqa: E402

from core.settings import DEFAULTS                               # noqa: E402
from ui import neutral_styles                                    # noqa: E402
from ui.styles import SPEC_GREEN                                 # noqa: E402
from ui import light_styles, styles                              # noqa: E402
from ui.theme import (APPEARANCE_DARK, APPEARANCE_LIGHT,         # noqa: E402
                      APPEARANCE_NEUTRAL, colour_links, link_colour)

REPO = Path(__file__).resolve().parent.parent
A_TAG = re.compile(r"<a\b", re.IGNORECASE)

#: Occurrences of "<a" in ui/ that do not go through `colour_links`, with why.
NOT_THROUGH_THE_HELPER = {
    ("ui/tooltip_button.py", 'if _rich and "<a href=\\"https://" in body:'):
        "a test for a link already in a help body, not a link",
}
#: Links in text built AWAY from where it is shown: (file, line) -> the
#: line where it is shown, which must call `colour_links`.
COLOURED_WHERE_SHOWN = {
    ("ui/main_window.py", "\"<a href='{url}'>argyllcms.com</a><br>\""):
        "colour_links(tr(_ARGYLL_NOT_FOUND_MSG).format(",
    ("ui/dialogs/settings_dialog.py",
     '"<a href=\\"{url}\\">open GitHub Releases</a> to see what is there."'):
        "self._update_status.setText(colour_links(text, SPEC_MAGENTA))",
}
#: Files whose links are drawn with a colour handed in by the caller.
OWN_COLOUR_FILES = {
    "ui/preset_note_link.py": "the preset and run-list notes draw their link "
                              "in the note's own colour, passed in as `colour`",
}


def _sources():
    for p in sorted((REPO / "ui").rglob("*.py")):
        yield p, p.read_text(encoding="utf-8").splitlines()


def test_every_link_built_in_ui_goes_through_the_one_helper():
    """Every `<a` in ui/ is built inside a `colour_links(...)` call that
    starts at most eight lines above it, so it takes `link_colour` (the
    window accent, or a warning box's own colour, or Neutral ink)."""
    bad = []
    for p, lines in _sources():
        rel = p.relative_to(REPO).as_posix()
        if rel in OWN_COLOUR_FILES or rel == "ui/theme.py":
            continue
        for i, line in enumerate(lines):
            if not A_TAG.search(line) or line.lstrip().startswith("#"):
                continue
            if (rel, line.strip()) in NOT_THROUGH_THE_HELPER:
                continue
            if '"""' in line or "``" in line:          # documentation
                continue
            if any("colour_links(" in x for x in lines[max(0, i - 8):i + 1]):
                continue
            shown = COLOURED_WHERE_SHOWN.get((rel, line.strip()))
            if shown and any(shown in x for x in lines):
                continue
            bad.append(f"{rel}:{i + 1}: {line.strip()[:100]}")
    assert not bad, "links not coloured by ui.theme.colour_links:\n" + \
        "\n".join(bad)


def test_every_help_markup_page_is_coloured_where_it_is_shown():
    """`core.help_markup.to_html` makes links from <https://…>; every window
    that shows its output colours them."""
    bad = []
    for p, lines in _sources():
        src = "\n".join(lines)
        if "to_html(" in src and "colour_links" not in src:
            bad.append(p.relative_to(REPO).as_posix())
    assert not bad


def test_colour_links_paints_and_underlines_and_keeps_a_named_colour():
    out = colour_links('a <a href="x" style="font-weight: normal;">b</a> '
                       "<a href='y'>c</a> <a href=\"z\" style=\"color:red\">d</a>",
                       SPEC_GREEN, APPEARANCE_LIGHT)
    assert out.count(f"color:{SPEC_GREEN}; text-decoration: underline;") == 2
    assert 'style="color:red"' in out
    assert "font-weight: normal;" in out


@pytest.mark.parametrize("mode,want", [
    (APPEARANCE_LIGHT, SPEC_GREEN), (APPEARANCE_DARK, SPEC_GREEN),
    (APPEARANCE_NEUTRAL, neutral_styles.NM_TEXT_MAIN)])
def test_link_colour_is_the_accent_or_neutral_ink(mode, want):
    assert link_colour(SPEC_GREEN, mode) == want


class _FakeSettings:
    def __init__(self, **over):
        self._s = {**DEFAULTS, **over}
        self._s["custom_output_path"] = tempfile.mkdtemp(prefix="chromiq-lc-")

    def get(self, k, d=None):
        return self._s.get(k, d)

    def set(self, k, v):
        self._s[k] = v


@pytest.fixture(scope="module")
def _app():
    return QApplication.instance() or QApplication([])


@pytest.mark.parametrize("mode", [APPEARANCE_LIGHT, APPEARANCE_DARK,
                                  APPEARANCE_NEUTRAL])
def test_the_scenario_line_link_is_the_window_accent(_app, mode):
    from ui.dialogs import scanner_colprof as sc
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    d = ScannerProfileDialog(object(), _FakeSettings(appearance=mode))
    try:
        d._select_scenario(sc.SCENARIO_INSTRUMENT)
        d._pq.setCurrentIndex(d._pq.findData("m"))
        text = d._scenario_note.text()
        m = re.search(r'<a href="scenario-again" style="color:([^;]+);'
                      r' text-decoration: underline;', text)
        assert m, text
        want = (neutral_styles.NM_TEXT_MAIN if mode == APPEARANCE_NEUTRAL
                else SPEC_GREEN)
        assert m.group(1) == want
    finally:
        d.deleteLater()


# ---------------------------------------- a link inside a warning box
def _lum(hexc):
    def ch(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (int(hexc[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def _contrast(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


@pytest.mark.parametrize("mode,want", [
    (APPEARANCE_LIGHT, light_styles.LM_WARN_TITLE),
    (APPEARANCE_DARK, styles.ACCENT_WARN),
    (APPEARANCE_NEUTRAL, neutral_styles.NM_TEXT_MAIN)])
def test_a_link_in_a_warning_box_takes_the_box_colour(mode, want):
    assert link_colour(SPEC_GREEN, mode, warning=True) == want


def test_the_light_warning_link_reads_on_the_cream():
    assert _contrast(light_styles.LM_WARN_TITLE, light_styles.LM_WARN_BG) >= 4.5
    assert _contrast(styles.ACCENT_WARN, styles.WARN_BG) >= 4.5


@pytest.mark.parametrize("mode", [APPEARANCE_LIGHT, APPEARANCE_DARK,
                                  APPEARANCE_NEUTRAL])
def test_the_saved_settings_warning_link_is_the_box_colour(_app, mode):
    """The ⚠ saved-everyday note is a `QLabel#warning`; its link follows
    the box, not the window's green."""
    from ui.dialogs import scanner_colprof as sc
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    from tests.test_the_window_says_what_the_profile_is_for import (
        _load_chart, _saved)
    store = _saved(scenario=sc.SCENARIO_EVERYDAY)
    store.set("appearance", mode)
    d = ScannerProfileDialog(object(), store)
    try:
        _load_chart(d, 864)
        d._sync_scenario_ui()
        note = d._scenario_note
        assert note.objectName() == "warning"
        m = re.search(r'<a href="scenario-again" style="color:([^;]+);',
                      note.text())
        assert m, note.text()
        want = {APPEARANCE_LIGHT: light_styles.LM_WARN_TITLE,
                APPEARANCE_DARK: styles.ACCENT_WARN,
                APPEARANCE_NEUTRAL: neutral_styles.NM_TEXT_MAIN}[mode]
        assert m.group(1) == want
    finally:
        d.deleteLater()


@pytest.mark.parametrize("mode", [APPEARANCE_LIGHT, APPEARANCE_NEUTRAL])
def test_a_markdown_document_link_takes_the_colour_too(_app, mode):
    """Preferences' licence page is a QTextBrowser.setMarkdown, whose links
    Qt paints in the palette's blue."""
    from PyQt6.QtWidgets import QTextBrowser
    from ui.styles import SPEC_MAGENTA
    from ui.theme import colour_document_links
    b = QTextBrowser()
    b.setMarkdown("See [the licence](https://example.org/l) here.")
    assert colour_document_links(b.document(), SPEC_MAGENTA, mode) == 1
    html = b.toHtml()
    want = link_colour(SPEC_MAGENTA, mode).lower()
    assert re.search(r'<a href="https://example.org/l"><span style="[^"]*'
                     r'text-decoration: underline;[^"]*color:' + want, html), html


def test_the_licence_page_colours_its_links():
    src = (REPO / "ui" / "dialogs" / "settings_dialog.py").read_text(encoding="utf-8")
    i = src.index("body.setMarkdown(notices)")
    assert "colour_document_links(body.document()" in src[i:i + 600]
