# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""The texts of the switch for the printer's black and white mode (a Beta,
4.3.138, `workflow.bw_mode`): its row in Preferences > Beta and its (i)."""
from __future__ import annotations

from core.file_manager import GREYSCALE_PRINT_ICC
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
           "difference. Or you install the profile for your picture program. "
           "Use one way or the other, never both."),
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
# copies, for which nothing is installed or chosen, or the original pictures
# through the installed profile.
# ---------------------------------------------------------------------------

def not_a_colour_profile() -> str:
    """Build Profile, the (i) of the black and white box."""
    return tr("**What it is not:** a colour profile. It is for black and white "
              "pictures only, and there are two ways to use it. The corrected "
              "copies do not depend on what the printer driver allows while a "
              "program manages the colours. The installed profile does: it "
              "saves you the copies, but it works only where the driver still "
              "offers its black and white mode then. Use one way or the other, "
              "never both.")


def the_other_way() -> str:
    """The window after the build: all a person needs there."""
    return tr("<b>Or without copies:</b> install the profile, let your picture "
              "program manage the colours and choose the profile there, with "
              "“Relative colorimetric” and “Black point compensation” (if your "
              "program has none, with “Perceptual” instead). This works only if "
              "your printer's black and white mode can still be chosen then. "
              "The copies do not depend on that and need no profile. Use "
              "either the installed profile or the copies, never both: the "
              "picture would be corrected twice.")


def choose_no_profile() -> str:
    """The picture window, under the settings of the chart."""
    return tr("Let the printer manage the colours. Choose no profile in the "
              "print window: the copies are corrected already.")


def where_the_profile_is() -> str:
    """"Where are my files?", the row of ``greyscale.icc``."""
    return tr("The black and white profile of that run, and what it was made "
              "from. It is only used inside ChromIQ: please do not install it "
              "or choose it in another program. The one for other programs is "
              "{file}.").format(file=GREYSCALE_PRINT_ICC)


def where_the_other_one_is() -> str:
    """"Where are my files?", the row of the profile that can be installed."""
    return tr("The same correction as a profile for picture programs. “Install "
              "Profile” on the Build Profile tab puts a copy of it where these "
              "programs look for profiles. It is not a colour profile, and "
              "ChromIQ never uses it as one.")


def install_help() -> str:
    """The (i) beside the install button."""
    from workflow.bw_mode.export import NAME
    return "\n\n".join((
        tr("This puts the profile where picture programs look for their "
           "profiles. The program then makes the correction itself while it "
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
           "stayed on; we have not made a print yet. No print made this way has "
           "been measured yet. The corrected copies are the safe way."),
        tr("**How to find it:** its name begins with “{name}”. Then come the "
           "project, the run (from the second one on), the paper, the quality, "
           "the tone and the colour tone. In a long name, “…” stands for "
           "letters that were left out.").format(name=NAME),
        tr("**The settings:** let the program manage the colours and choose "
           "this profile, “Relative colorimetric” and “Black point "
           "compensation”. By calculation, the print then gets the same "
           "greys as from a corrected copy. Without black point compensation "
           "the shadows turn solid black. If your program has no “Black point "
           "compensation”, choose “Perceptual” instead. Use the paper and the "
           "printer settings of the chart."),
        tr("**Either the profile or the corrected copies, never both:** a "
           "corrected copy that is printed with this profile is corrected "
           "twice, and its tones are wrong. Print your original pictures with "
           "it."),
        tr("**Not for colour:** every picture comes out in black and white, "
           "by how light each colour is. For pictures in colour, use a colour "
           "profile."),
        tr("**After you build the profile again:** install it again as well "
           "and click “Replace”. Until then your programs use the old one. If "
           "you changed the paper, the quality, the tone or the colour tone, "
           "the profile gets a new name: then nothing is replaced, and the old "
           "one stays installed beside it until you delete it."),
    ))
