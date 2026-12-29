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
           "and grey inks, which gives neutral pictures without a colour "
           "tint. The printer mixes the greys itself, so a colour profile "
           "cannot be used with it, and on many papers some tones come out "
           "darker or lighter than in the picture."),
        tr("With this switched on, ChromIQ can measure that mode for your "
           "printer and paper: you print a chart of 51 greys, measure it, and "
           "build a black and white profile from it. With that profile, "
           "ChromIQ prepares copies of your pictures that make up for the "
           "difference."),
        tr("**Where you find it:** in Create Chart, in the list of presets, "
           "under “Black and white mode”. There is a chart for each of the "
           "usual instruments, for A4 and Letter paper. Pick one, and Create "
           "Chart and Print Chart tell you the rest."),
        tr("**Good to know:** you print the chart and your pictures from the "
           "program you normally use, with the same paper, quality and tone "
           "each time. ChromIQ itself does not print in this mode. The greys "
           "are only as good as the printer's own mode: ChromIQ corrects how "
           "light or dark they are, not their tint."),
        tr("**How far it was tried:** on paper with one Epson printer so far, "
           "not yet with a Canon."),
        tr("With this off (the default), nothing of it is shown and ChromIQ "
           "works exactly as before."),
        tr("The change takes effect the next time you start ChromIQ."),
        tr("**Default:** off"),
    ))
