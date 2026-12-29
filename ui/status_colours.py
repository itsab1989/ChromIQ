"""The colours of a status: the one place they are decided.

A short line that says "this is fine", "note this" or "this is a problem" takes
ChromIQ's own accents, the same in every window (the owner, 2026-12-29). Before,
each window had brought its own green, orange or red.

======== ============================== =========
kind     what it says                   accent
======== ============================== =========
ok       fine, found, saved, up to date green
hint     a hint, a warning, a restart   amber
problem  not found, does not fit,       magenta
         a project of this name exists
======== ============================== =========

As TEXT all three are darkened on Light, exactly as for the verdicts under the
previews (:func:`ui.preview_details_fold.verdict_text_ink`); frames and bars
keep the plain accent. Neutral has no hues: :func:`ui.widgets.set_ink` turns all
three into dark ink there.

Use :func:`set_status_ink` for a label, :func:`status_ink` for a ``<span>``
(and write the text again when the appearance changes), :func:`notice_colours`
for a box with a longer text, whose words stay ordinary text on a quiet ground:
only its frame, and a heading if it has one, is amber.

What does NOT belong here: buttons that stop or delete something, errors that
block a step, marks drawn on the chart, a colour that stands for a real colour
or a curve, and the measurement report.
``tests/test_status_colours_have_one_home.py`` finds a new colour written into
a window.
"""
from __future__ import annotations

from typing import NamedTuple

from ui.styles import SPEC_AMBER, SPEC_MAGENTA, TEXT_MAIN, WARN_BG

#: What a status label remembers instead of a colour, so that
#: `ui.widgets.reapply_ink` can answer again for another appearance.
STATUS_PREFIX = "status:"

#: The verdict each kind is, in `verdict_text_ink`'s words.
_VERDICT = {"ok": "ok", "hint": "close", "problem": "fast"}

#: The solid notice bar over the chart preview: the plain amber in Light and
#: Dark. The text is a shade darker than it was on the paler amber, so that it
#: reads as well as before (10.6:1).
BAR_GROUND = SPEC_AMBER
BAR_INK = "#1a1000"


def status_text_colour(kind: str, mode: "str | None" = None) -> str:
    """The Light / Dark colour of a status written as text."""
    from ui.preview_details_fold import verdict_text_ink
    return verdict_text_ink(_VERDICT[kind], mode)


def status_ink(kind: str, mode: "str | None" = None) -> str:
    """:func:`status_text_colour` with Neutral's rule, for a ``<span>``."""
    from ui.theme import ink_for
    return ink_for(status_text_colour(kind, mode), mode)


def set_status_ink(widget, kind: str, extra: str = "") -> None:
    """Colour a status label; it follows a change of the appearance."""
    if kind not in _VERDICT:
        raise KeyError(kind)
    from ui.widgets import set_ink
    set_ink(widget, STATUS_PREFIX + kind, extra)


class NoticeColours(NamedTuple):
    ground: str
    frame: str
    title: str
    body: str


def notice_colours(mode: "str | None" = None) -> NoticeColours:
    """A box with a longer notice, for Light and Dark. (Neutral's shape comes
    from `ui.widgets.banner_qss` / `info_box_qss`.)"""
    from ui.light_styles import LM_WARN_BG, LM_WARN_TEXT
    from ui.theme import has_dark_ground
    from ui.theme import active_mode
    title = status_text_colour("hint", mode)
    if has_dark_ground(mode or active_mode()):
        return NoticeColours(WARN_BG, SPEC_AMBER, title, TEXT_MAIN)
    return NoticeColours(LM_WARN_BG, SPEC_AMBER, title, LM_WARN_TEXT)


def notice_qss(mode: "str | None" = None) -> str:
    """The style of a one-label notice box."""
    from ui.widgets import banner_qss
    look = notice_colours(mode)
    return banner_qss(look.body, look.ground, mode, "warn", edge=look.frame)


def error_notice_qss(mode: "str | None" = None) -> str:
    """A notice that a file could not be read or saved: magenta on a pale
    magenta ground, the words darker in Light as every magenta text."""
    from ui.widgets import banner_qss
    return banner_qss(status_text_colour("problem", mode),
                      "rgba(255,69,115,0.12)", mode, "error",
                      edge=SPEC_MAGENTA)
