# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""The texts behind the (i) buttons of the frame for camera photos (a
Beta, #223, `workflow.camera_frame.support`): the frame's row and the centre
cross's row in Create Chart > Manual, and the switch in Preferences > Beta. Basti's rule: a control row is
a label, the control and an (i); everything it means is said here, never
under the control."""
from __future__ import annotations

from core.i18n import tr


def edge_frame_help() -> str:
    """The (i) of "Frame for camera photos:" in Create Chart > Manual."""
    return "\n\n".join((
        tr("A frame helps when you want to photograph or scan this chart "
           "later, to make a profile for a camera or a scanner in Tools > "
           "Build profile with scanner or camera. Light that falls unevenly "
           "across the sheet (one side brighter than the other, or darker "
           "corners) makes the colours on one side look lighter than on the "
           "other, and the profile then learns that mistake. A frame of known "
           "white and black round the patches lets ChromIQ see how even the "
           "light was, and whether the photo was exposed well."),
        tr("**Off:** no frame. The chart is built exactly as without this "
           "option."),
        tr("**Thin frame outside the patches:** black bars are printed round "
           "the patch area, in the margin, with plain paper between them. "
           "They use none of your patches, and your instrument does not "
           "measure them. Their black is the black of your patch set, printed "
           "with the same inks, and their white is your paper. "
           "ChromIQ puts them only where the paper is free, never on labels, "
           "marks or the clip border, and on a strip chart at least 10 mm "
           "away from the ends of the strips, where your instrument starts "
           "and stops reading. A side without room gets no bars, and the "
           "Create Chart log says which side. Larger margins make room for "
           "them."),
        tr("**Measured edge patches:** the outer patches of every page become "
           "white and black patches in turn, in fixed places, like the edge "
           "of a ColorChecker SG, and your instrument measures them with all "
           "the others. The white is the paper white of your patch set and the "
           "black is its black. Your own patches keep their number: the "
           "frame comes on top of them, and the chart gets another page if "
           "they no longer fit. With Auto patch count on, the frame is taken "
           "out of the count, so the pages stay full. Only the patches inside "
           "the frame are shuffled, and the same seed with the same settings "
           "always gives the same chart. After the scanner and camera tool has "
           "read a photo of such a chart, its log says how even the light was "
           "across the sheet and how well the photo was exposed, from the "
           "white and black patches of the frame."),
        tr("**What it costs:** a frame of measured edge patches uses patches, "
           "and on a small page that is a large share: on a 4 x 6 inch page "
           "for the i1Pro, for example, it takes 36 of 96 places. The "
           "ColorChecker SG spends about 31 % of its patches on its frame. "
           "The Chart layout information shows how many edge patches a chart "
           "has. A page needs at least 3 strips of 3 patches for a frame with "
           "patches of your own inside it; where the page is smaller, this "
           "choice is greyed and its tooltip says why. A later page of a "
           "chart that has fewer strips than that gets no frame, and the log "
           "says so."),
        tr("**Good to know:** a frame sees only the edge of the sheet. A "
           "bright spot or a reflection in the middle of the photo does not "
           "show in it. On a chart with measured edge patches, “Keep very "
           "dark patches away from very light ones” is not used, and a "
           "calibration chart keeps its ramps in the order ArgyllCMS made "
           "them, inside the frame. The frame works with every instrument "
           "that ChromIQ lays charts out for; on a Barbieri Spectro 100xy "
           "chart the check patches move one place inward, off the frame. "
           "The frame is part of the chart's layout, so it is kept by Save as "
           "Defaults, in presets and with each target."),
        tr("This is a beta option (Preferences > Beta > Frame for camera "
           "photos). Only the layout engine of ChromIQ lays it out, so it is "
           "offered while “Use the ChromIQ layout engine instead of printtarg” is "
           "on."),
        tr("**Default:** off"),
    ))


def centre_cross_help() -> str:
    """The (i) of "Centre cross of white and black patches" in Create Chart >
    Manual (the same Beta; Basti, 2026-12-11)."""
    return "\n\n".join((
        tr("The centre cross is for charts you want to photograph or scan "
           "later, like the frame above it. A frame shows how the light falls "
           "along the edge of the sheet, but not what happens in the middle. "
           "Many lenses and lights make the middle of a photo a little "
           "brighter than its edges (photographers call this vignetting), and "
           "a light that is too close can do the opposite. The cross puts "
           "known white and black patches through the middle of the sheet, so "
           "the middle can be compared with the edge."),
        tr("**What it is:** with this ticked, the middle strip of every page "
           "and the middle patch of every strip become a cross of black "
           "patches, with a white patch in the very centre and on every "
           "fourth place along each arm from it. The white is the paper white "
           "of your patch set and the black is its black, the same two the "
           "frame uses. They are ordinary patches in fixed places: your "
           "instrument measures them with all the others. Only your own "
           "patches are shuffled round them, and the same seed with the same "
           "settings always gives the same chart."),
        tr("**With and without the frame:** the cross works on its own, with "
           "the frame set to Off, with the thin frame outside the patches, or "
           "with measured edge patches. With measured edge patches the cross "
           "stops one place short of the edge on every side, so the two never "
           "share a patch. After the scanner and camera tool has read a photo "
           "of the chart, its log compares the white patches of the cross "
           "with those of the frame, and says whether the middle of the sheet "
           "got more light, less light or the same light as its edge. Without "
           "measured edge patches it judges the light from the cross alone: "
           "how even its white patches are, and how well the photo was "
           "exposed."),
        tr("**What it costs:** one strip and one row of patches on every "
           "page. On a page of 21 strips of 21 patches that is 41 patches, or "
           "37 inside a frame of measured edge patches. Your own patches keep "
           "their number: the cross comes on top of them, and the chart gets "
           "another page if they no longer fit. With Auto patch count on, the "
           "cross is taken out of the count, so the pages stay full. The "
           "Chart layout information shows how many cross patches a chart "
           "has."),
        tr("**When to leave it off:** when you measure the chart only with "
           "your instrument and never photograph or scan it, the cross only "
           "costs patches. On a small page it is a large share, too. A page "
           "needs at least 3 strips of 3 patches for a cross, or 5 strips of 5 "
           "with measured edge patches round it; where the page is smaller, "
           "this box is greyed and its tooltip says why. A later page with "
           "fewer strips gets no cross, and the log says so."),
        tr("**Good to know:** on a chart with a centre cross, “Keep very dark "
           "patches away from very light ones” is not used. On a Barbieri "
           "Spectro 100xy chart a check patch that would land on the cross is "
           "left out, and the cross keeps its places. The choice is part of "
           "the chart's layout, so it is kept by Save as Defaults, in presets "
           "and with each target."),
        tr("This is a beta option (Preferences > Beta > Frame for camera "
           "photos). Only the layout engine of ChromIQ lays it out, so it is "
           "offered while “Use the ChromIQ layout engine instead of printtarg” "
           "is on."),
        tr("**Default:** off"),
    ))


def camera_frame_beta_help() -> str:
    """The (i) of Preferences > Beta > "Frame for camera photos (beta)"."""
    return "\n\n".join((
        tr("This option is for charts you want to photograph or scan later, "
           "to make a profile for a camera or a scanner in Tools > Build "
           "profile with scanner or camera. It was asked for by a person who "
           "makes camera profiles from printed charts and wanted white and "
           "black patches round the chart, as the ColorChecker SG has them, "
           "to check that the light was even."),
        tr("What turning this on adds, after a restart of ChromIQ, in Create "
           "Chart, Manual, with the ChromIQ layout engine: a group “Camera "
           "and scanner targets” with two choices. “Frame for camera photos”: "
           "Off, a thin frame of black bars outside the patches that costs no "
           "patches, or a frame of measured edge patches, white and black in "
           "turn. And “Centre cross of white and black patches”, a cross of "
           "measured patches through the middle of every page, with or "
           "without a frame. Their (i) buttons explain each one. In the "
           "scanner and camera tool, the log then says how even the light was "
           "across a photo of such a chart, whether the middle got the same "
           "light as the edge, and how well it was exposed."),
        tr("How far it has been tried: the charts were made and checked by "
           "ChromIQ's own tests and on screen, for every instrument ChromIQ "
           "lays charts out for. Nobody has printed, measured and "
           "photographed one yet. Please tell us on GitHub (issue 223) how "
           "your instrument read the frame, and how the light check looked "
           "for your photos. The limits it uses are proposals: in 8-bit values, "
           "the white patches within 3 of their average for even light, and "
           "between 180 and 242 (about 235 is ideal) for a good exposure."),
        tr("If you turn this off again, charts made with a frame stay exactly "
           "as they are and can still be measured. Create Chart does not "
           "draw such a chart again while the option is off, so that it is "
           "never made without its frame by mistake. Your saved choice is "
           "kept for the day you turn the option on again."),
        tr("With this off (the default), nothing changes: Create Chart and "
           "every chart are exactly as before."),
        tr("The change takes effect the next time you start ChromIQ."),
        tr("**Default:** off"),
    ))
