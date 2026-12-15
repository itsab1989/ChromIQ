# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""The texts of the one camera switch, "Camera profiles (beta)" (4.3.108,
`workflow.camera_beta`): its row in Preferences > Beta, its (i), and the
window that asks before it is switched on.

Basti, 2026-12-14: the three camera Betas become one, "because all of this
touches the same tool". The (i) explains the three parts one after the other.
Each part's paragraphs are the ones its own switch had (same keys, so every
language keeps its checked translation); only the opening, the part headings
and the closing are new, and the sentences that compared one switch with
another are left out, because there is no other switch any more.
"""
from __future__ import annotations

from core.i18n import tr


def switch_label() -> str:
    """The row's text in Preferences > Beta."""
    return tr("Camera profiles (beta)")


def _frame_part() -> "list[str]":
    """The frame for camera photos, and what grew round it (4.3.102 to
    4.3.106): the light check, light fall-off, lens distortion, lens data."""
    from ui.dialogs.camera_frame_help import camera_frame_beta_paragraphs
    paras = camera_frame_beta_paragraphs()
    # purpose, what it adds, how far it was tried, turning it off again
    return [tr("**Part 1: a frame for camera photos, and lens corrections**")] \
        + paras[:2] + [tr(
            "In the scanner and camera tool it also adds the rows “Light "
            "fall-off correction” and “Lens distortion”, which make up for a "
            "lens's darker corners and bent lines, and under this switch a "
            "lens database (Lensfun) that those rows can use for many "
            "cameras and lenses. Their (i) buttons explain each one.")] \
        + paras[2:4]


def _dcp_part() -> "list[str]":
    """DCP camera profiles and raw photos (4.3.102)."""
    from workflow.dcp_texts import beta_switch_paragraphs
    return ([tr("**Part 2: DCP camera profiles and raw photos**")]
            + beta_switch_paragraphs())


def _printer_part() -> "list[str]":
    """A printer profile measured with a camera (4.3.107)."""
    from ui.dialogs import camera_printer_help as P
    return [
        tr("**Part 3: a printer profile measured with a camera**"),
        # 4.3.112: the list has three camera entries now, and the old
        # paragraph's "nothing else changes" no longer held
        tr("This part is the last two camera entries of the Usage scenario "
           "list: “A profile for my camera, so it can stand in for a "
           "measuring instrument” and “A profile for my printer, measured "
           "with this camera”."),
        P.how_it_works(),
        P.what_to_expect(),
        P.what_you_need(),
        tr("The guide “A printer profile measured with a camera” in ChromIQ's "
           "documentation walks through every step with pictures."),
    ]


def scenario_list_paragraph() -> str:
    """What the switch does to the Usage scenario list (4.3.112, approved by
    Basti on 2026-12-15)."""
    return tr(
        "In Tools > Build profile with scanner or camera, the Usage scenario "
        "list then tells scanners and cameras apart. Its first entry is "
        "called “A profile for my scanner, for everyday scanning”, and three "
        "camera entries follow the three scanner ones: “A profile for my "
        "camera, for everyday photos”, “A profile for my camera, so it can "
        "stand in for a measuring instrument” and “A profile for my printer, "
        "measured with this camera”. The rows for camera photos are in the "
        "group “For camera photos”, which only the camera entries show; the "
        "scanner entries show none of them.")


def beta_help() -> str:
    """The (i) of the switch in Preferences > Beta."""
    return "\n\n".join(
        [tr("This one switch turns on everything ChromIQ has in beta for "
            "camera and scanner profiles, that is for Tools > Build profile "
            "with scanner or camera and the charts you make for it. It has "
            "three parts, explained one after the other below, and you can "
            "use each part on its own: you do not have to use the others."),
         tr("Until ChromIQ 4.3.107 these were three switches: “Frame for "
            "camera photos”, “DCP camera profiles in the scanner and camera "
            "tool” and “Printer profile measured with a camera”. If any of "
            "them was on, this switch is on."),
         scenario_list_paragraph()]
        + _frame_part() + _dcp_part() + _printer_part()
        + [tr("With this off (the default), none of the three parts is "
              "shown: Create Chart, the scanner and camera tool and every "
              "chart are exactly as before, and no DCP file is written."),
           tr("The change takes effect the next time you start ChromIQ."),
           tr("**Default:** off")])


def consent_text() -> str:
    """What the window asks when the switch is ticked. The printer part is
    the one that asked before (4.3.107); its words are kept."""
    from ui.dialogs import camera_printer_help as P
    return "\n\n".join((
        tr("You are switching on the camera profiles beta: the frame for "
           "camera photos with its lens corrections, DCP camera profiles, and "
           "printer profiles measured with a camera. The last of these needs "
           "a few plain words first."),
        P.how_it_works(),
        "•  " + P.what_to_expect() + "\n\n•  " + P.what_you_need() + "\n\n•  "
        + tr("You can switch this off again at any time, and ChromIQ then "
             "works as before. Measurements made with it stay in their runs "
             "and still build."),
        tr("Please read this part carefully: this is a beta, and using it is "
           "at your own risk. The accuracy figures come from simulations, not "
           "yet from real photos. If anything behaves in a way you do not "
           "expect, please tell us what you saw in the project's GitHub "
           "issues. Every report helps."),
        tr("Would you like to switch it on?"),
    ))
