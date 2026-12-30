"""#130 (Knut, 2026-07-28): the "Overview of Main Actions" card.

    *"Call this table 'Overview of Main Actions' and create this as a separate
    help card next to the Getting Started Card. Make sure the card uses the
    table format, like html table, to get the nice look. Also, when there is
    only one action alternative, you do not need to show (a) in front."*

Four requirements, each tested: the **name**, its **place** beside the tour, the
**table** format, and the **lettering only where it earns its place**.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication              # noqa: E402

from ui.main_actions import (ACTION_ROWS, CANNOT_ROWS,  # noqa: E402
                             main_actions_card_subtitle,
                             main_actions_card_title, main_actions_html)


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_it_is_called_what_he_called_it():
    assert main_actions_card_title() == "Overview of Main Actions"


def test_it_sits_next_to_the_getting_started_card(qapp):
    from ui.dialogs.welcome_dialog import WORKFLOWS
    assert WORKFLOWS[0]["key"] == "getting_started"
    assert WORKFLOWS[1]["key"] == "main_actions", "it must sit beside the tour"


def test_the_window_knows_how_to_render_it(qapp):
    import inspect

    from ui.dialogs import welcome_dialog
    src = inspect.getsource(welcome_dialog)
    assert '"main_actions"' in src and "main_actions_html" in src


def test_it_really_is_a_table(qapp):
    html = main_actions_html()
    assert html.count("<table") == 2, "the actions, and what cannot be done"
    assert "<th>" in html and "<td>" in html


def test_a_single_route_is_not_lettered(qapp):
    """His words: "when there is only one action alternative, you do not need
    to show (a) in front"."""
    html = main_actions_html()
    for action, routes in ACTION_ROWS:
        if len(routes) != 1:
            continue
        row = html.split(f"<b>{action}</b>", 1)
        assert len(row) == 2, action
        cell = row[1].split("</tr>", 1)[0]
        assert "(a)" not in cell, f"{action} has one route but is lettered"


def test_several_routes_are_lettered(qapp):
    html = main_actions_html()
    multi = [a for a, r in ACTION_ROWS if len(r) > 1]
    assert multi, "the point of the card is that most actions have several"
    for action in multi:
        cell = html.split(f"<b>{action}</b>", 1)[1].split("</tr>", 1)[0]
        assert "(a)" in cell and "(b)" in cell, action


def test_every_action_and_every_route_reaches_the_page(qapp):
    import html as _h
    page = main_actions_html()
    for action, routes in ACTION_ROWS:
        assert _h.escape(action, quote=False) in page, action
        for r in routes:
            assert _h.escape(r, quote=False) in page, r


def test_the_cannot_do_list_is_carried_with_it(qapp):
    """He asked for it to be kept with the actions."""
    import html as _h
    page = main_actions_html()
    assert "What ChromIQ cannot do today" in page
    for what, instead in CANNOT_ROWS:
        assert _h.escape(what, quote=False) in page, what
        assert _h.escape(instead, quote=False) in page, what


def test_printing_through_a_profile_is_a_main_action_now():
    """Knut's ruling of 2026-08-13 supersedes his 2026-08-01 one: feature A
    shipped in 4.0.0, so printing through a profile moves OUT of the
    future-improvements table and INTO the main actions list — with the
    exact controls named and the prerequisite stated."""
    assert not any("Print through a profile" in c[0] for c in CANNOT_ROWS), \
        "the future-improvement row must be gone — the feature shipped"
    row = next((r for r in ACTION_ROWS
                if "verification chart through your profile" in r[0]), None)
    assert row is not None, "it must appear in the main actions list"
    _what, routes = row
    body = " ".join(routes)
    assert "Through the profile" in body, "it must name the exact control"
    assert "nothing is converted twice" in body, "it must explain WHY"
    # not "ChromIQ keeps it off": in a Windows print dialog the user does that
    assert "colour adjustment off" in body
    assert "verification run" in body, "it must state the prerequisite"


def test_the_future_improvements_are_marked_as_such():
    """The list shrinks as things get built, and that is the point of it.

    Knut, #130 beta.120: *"Remove row 1, as this now exists as button
    Duplicate."* So this checks the PROPERTY — anything held out as coming
    later says so in the same words — rather than a count, which a shipped
    feature is supposed to reduce.
    """
    marked = [w for w, i in CANNOT_ROWS if "possible future improvement" in i]
    assert marked, "the ones worth revisiting should say so"
    assert not any("Duplicate a run complete" in w for w, _i in CANNOT_ROWS), \
        "Duplicate exists now; it cannot still be listed as something ChromIQ cannot do"


def test_no_bracketed_plural(qapp):
    for text in (main_actions_html(), main_actions_card_title(),
                 main_actions_card_subtitle()):
        assert "(s)" not in text


def test_every_row_string_reaches_the_translation_catalogue():
    """The fault this test was written to catch, and did: strings translated
    only at render time are INVISIBLE to the extractor, so they would silently
    stay English through a translation pass. Every row literal is wrapped in
    tr() where it is defined, so the extractor sees it."""
    import sys
    sys.path.insert(0, "scripts")
    from i18n_extract import extract_keys
    keys = extract_keys()

    # A row may be a catalogue key outright, or the result of formatting one —
    # the platform's file-manager name is substituted where the row is defined
    # (#130, Knut 2026-07-29: "Finder" is Mac-only and must follow the
    # platform). The KEY is still the tr() literal with its placeholder, which
    # is what a translator sees; only the rendered row carries the name.
    # …and the SAME applies to the system's recycle folder, for the same reason
    # and by the same precedent: "Trash" is a macOS word, Windows has a Recycle
    # Bin and Linux a Wastebasket, so an instruction to "open the Trash" names
    # something a Windows user cannot find. Measured on German Windows 11,
    # 2026-08-28. The key keeps its placeholder; only the rendered row carries
    # the platform's own noun.
    from core.platform_paths import file_manager_name
    from core.trash import trash_name
    rendered = {}
    for k in keys:
        if "{manager}" not in k and "{trash}" not in k:
            continue
        try:
            rendered[k.format(manager=file_manager_name(),
                              trash=trash_name())] = k
        except (KeyError, IndexError):
            pass          # other placeholders in the same key — not our row

    def reaches_the_catalogue(s: str) -> bool:
        return s in keys or s in rendered

    missing = []
    for action, routes in ACTION_ROWS:
        for s in [action, *routes]:
            if not reaches_the_catalogue(s):
                missing.append(s)
    for what, instead in CANNOT_ROWS:
        for s in (what, instead):
            if not reaches_the_catalogue(s):
                missing.append(s)
    assert not missing, f"never translatable: {missing[:3]}"


# ---- the card icons Knut chose (#130, 2026-07-28) -----------------------
def test_both_new_cards_have_their_own_icon(qapp):
    """He picked B for each: "Getting started: B — Interface map" and
    "Overview of Main Actions: B — Branching routes". Before this, both cards
    fell through to the default and showed nothing."""
    import inspect

    from ui.dialogs.welcome_dialog import WorkflowIcon
    src = inspect.getsource(WorkflowIcon.paintEvent)
    assert 'self._key == "getting_started"' in src
    assert 'self._key == "main_actions"' in src


def test_the_icons_paint_without_error(qapp):
    from PyQt6.QtGui import QImage
    from ui.dialogs.welcome_dialog import WorkflowIcon
    for key in ("getting_started", "main_actions"):
        for mode in ("dark", "light"):
            w = WorkflowIcon(key)
            w.set_appearance(mode)
            img = QImage(96, 96, QImage.Format.Format_ARGB32)
            img.fill(0)
            w.render(img)                      # must not raise
            assert img.width() == 96


def test_each_icon_actually_draws_something(qapp):
    """A key that falls through the if/elif chain paints nothing at all —
    which is exactly what these two cards did before."""
    from PyQt6.QtGui import QImage
    from ui.dialogs.welcome_dialog import WorkflowIcon
    for key in ("getting_started", "main_actions"):
        w = WorkflowIcon(key)
        w.set_appearance("dark")
        img = QImage(96, 96, QImage.Format.Format_ARGB32)
        img.fill(0)
        w.render(img)
        painted = sum(1 for y in range(0, 96, 3) for x in range(0, 96, 3)
                      if img.pixelColor(x, y).alpha() > 0)
        assert painted > 40, f"{key} painted almost nothing ({painted})"


def test_they_use_the_shared_accent(qapp):
    """One magenta accent, like every other card icon."""
    import inspect

    from ui.dialogs.welcome_dialog import WorkflowIcon
    src = inspect.getsource(WorkflowIcon.paintEvent)
    block = src.split('self._key == "getting_started"', 1)[1].split("elif", 2)
    assert "accent" in block[0], "the Getting started icon has no accent"


@pytest.mark.parametrize("lang", ["de", "es", "fr", "it", "ja", "nl", "no", "pl",
                                  "pt", "ru", "sv", "uk", "zh_CN"])
def test_the_headings_are_in_the_language_of_chromiq(monkeypatch, lang):
    """The headings and the two sentences were handed to a helper that
    translated them, so no catalogue ever heard of them and both tables had
    English headings in every language (4.3.138)."""
    import json

    from core.resource_path import resource_path
    from ui import main_actions
    said = json.loads(resource_path(f"data/i18n/{lang}.json").read_text(
        encoding="utf-8"))
    asked = []

    def tr(text):
        asked.append(text)
        return said[text]              # KeyError: a text without a translation
    monkeypatch.setattr(main_actions, "tr", tr)
    html = main_actions_html()
    for text in ("How to do it", "Not possible today", "What to do instead",
                 "What ChromIQ cannot do today"):
        assert text in asked and text not in html
        assert main_actions._esc(said[text]) in html
