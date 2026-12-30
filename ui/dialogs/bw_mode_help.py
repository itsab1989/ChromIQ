# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""The texts of the switch for the printer's black and white mode (a Beta,
4.3.138, `workflow.bw_mode`): its row in Preferences > Beta and its (i)."""
from __future__ import annotations

from core.i18n import tr


def switch_label() -> str:
    """The row's text in Preferences > Beta."""
    return tr("Pictures in the printer's own black and white mode (beta)")


def beta_help() -> str:
    """The (i) of the switch in Preferences > Beta."""
    return "\n\n".join((
        tr("Many photo printers have a black and white mode of their own "
           "(Epson: “Black and White Photo” or “Advanced B&W Photo”, Canon: "
           "“Black and White Photo Print”). It prints mostly with the black "
           "and grey inks, so that the greys have hardly any unwanted colour "
           "tint. The printer mixes the greys itself, so the usual colour "
           "profiles do not fit it, and on many papers some tones come out "
           "darker or lighter than in the picture."),
        tr("With this switched on, ChromIQ can measure that mode for your "
           "printer and paper: you print a chart of 51 greys, measure it, and "
           "build a black and white profile from it. With that profile, "
           "ChromIQ prepares copies of your pictures that make up for the "
           "difference."),
        tr("**Where you find it:** in Create Chart, click “Manual”. The list of "
           "presets there has a group “Black and white mode”, with a chart for "
           "each of the usual instruments, for A4 and Letter paper. Pick one, "
           "and Create Chart and Print Chart tell you the rest."),
        tr("**Good to know:** you print the chart and your pictures from the "
           "program you normally use, with the same paper, quality and tone "
           "each time. ChromIQ itself does not print in this mode. The greys "
           "are only as good as the printer's own mode: ChromIQ corrects how "
           "light or dark they are, not their tint."),
        tr("**How far it was tried:** on paper with one Epson printer and one "
           "paper so far. Canon printers and other Epson printers were not "
           "tried."),
        tr("With this off (the default), nothing of it is shown and ChromIQ "
           "works exactly as before. A black and white chart you made earlier "
           "is then treated like a chart for colour. Switch this on again "
           "before you go on with it."),
        tr("The change takes effect the next time you start ChromIQ."),
        tr("**Default:** off"),
    ))


# ---------------------------------------------------------------------------
# HOW THE PROFILE IS USED: every sentence that says so (but the steps of the
# picture window's help), in one place. Two ways, never both: the corrected
# copies, for which nothing is installed or chosen, or the saved ICC profile.
# ---------------------------------------------------------------------------

def not_a_colour_profile() -> str:
    """Build Profile, the (i) of the black and white box."""
    return tr("**What it is not:** a colour profile. ChromIQ uses it to "
              "prepare copies of your pictures. For these copies you install "
              "nothing, and you choose no profile in the print window. “Save "
              "ICC Profile…” is for another way to print. The (i) beside that "
              "button explains it.")


def nothing_to_install() -> str:
    """The window after the build."""
    return tr("For the corrected copies you install nothing, and you choose no "
              "profile in the print window: the correction is already in "
              "them.")


def choose_no_profile() -> str:
    """The picture window, under the settings of the chart."""
    return tr("Let the printer manage the colours. Choose no profile in the "
              "print window: the copies are corrected already.")


def where_the_profile_is() -> str:
    """"Where are my files?", the row of ``greyscale.icc``."""
    return tr("The black and white profile of that run, and what it was made "
              "from. It is only used inside ChromIQ: please do not install it "
              "or choose it in another program. For other programs there is "
              "“Save ICC Profile…” on the Build Profile tab.")


def where_saved_ones_are() -> str:
    """"Where are my files?", the row of the saved ICC profile."""
    return tr("The ICC profile for your printer's black and white mode, if you "
              "saved one with “Save ICC Profile…” and kept the folder ChromIQ "
              "suggests. It is your file: ChromIQ does not use it itself.")


def icc_help() -> str:
    """The (i) beside "Save ICC Profile…"."""
    return "\n\n".join((
        tr("This saves an ICC profile that you can choose in your picture "
           "program. The program then makes the correction itself while it "
           "prints, and you need no corrected copies. In a program with a "
           "print preview for profiles, it also shows on screen how light or "
           "dark the print will be, and its tint."),
        tr("**When it works:** only when your printer's black and white mode "
           "can still be chosen while the program manages the colours. Some "
           "printer drivers do not allow that. You can find out without "
           "printing: choose the profile in the print window, then look in the "
           "printer's own settings."),
        tr("**What we know so far:** on Windows it was possible with an Epson "
           "SC-P800. On a Mac with an Epson ET-8550 it was not: the black and "
           "white mode was locked. On a Mac with a Canon PRO-300 the mode "
           "stayed on, but nothing was printed. No print made this way has "
           "been measured yet. The corrected copies are the safe way."),
        tr("**The settings:** let the program manage the colours and choose "
           "this profile, “Relative colorimetric” and “Black point "
           "compensation”. The print then gets the same greys as from a "
           "corrected copy. Without black point compensation the shadows turn "
           "solid black. “Perceptual” is right as well. Use the paper and the "
           "printer settings of the chart."),
        tr("**Either the profile or the corrected copies, never both:** a "
           "corrected copy that is printed with this profile is corrected "
           "twice, and its tones are wrong. Print your original pictures with "
           "it."),
        tr("**Not for colour:** every picture comes out in black and white, "
           "by how light each colour is. For pictures in colour, use a colour "
           "profile."),
    ))
