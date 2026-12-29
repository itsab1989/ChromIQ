"""The "Getting Started" card (#130, Knut 2026-07-28).

His brief: *"make suggested text for a new 'Getting Started' help card, listing
all basic and normal actions, with alternative ways to achieve the goals. The
help card must start by identifying the main areas of the user interface, what
they are called and where they are and what they are used for."*

So the card is in that order: **where things are**, then **the five steps**,
then **the alternative routes** — because the survey behind it (posted on #130)
found that almost every action has two or three ways to reach it, and a new user
only ever finds one of them.

Each paragraph is its own ``tr()`` string, like :mod:`ui.file_guide`, so the
card translates a piece at a time rather than as one wall of text.
"""
from __future__ import annotations

import html

from core.i18n import tr
from core.trash import trash_name
from ui.keyboard_help import keys_for


def getting_started_card_title() -> str:
    return tr("Getting started (a tour of ChromIQ)")


def getting_started_card_subtitle() -> str:
    return tr("Where everything is, the five steps from blank page to finished "
              "profile, and the different ways to reach the same result.")


# ---------------------------------------------------------------------------
# 1. The areas of the interface
# ---------------------------------------------------------------------------

def _run_list_sentence() -> str:
    """The run list's descriptions (4.3.78) and its Change Order line
    (4.3.83), in the words the list itself uses."""
    return tr("The open “Profile run” list shows each run's description. "
              "With two runs or more, and “Run type” not set to "
              "Calibration, its last line opens Change Order.")


def _beta_measure_pointer() -> str:
    from ui.help_beta_notes import getting_started_measure_tail
    return getting_started_measure_tail()


def _areas() -> "list[tuple[str, str, str]]":
    """(area, where it is, what it is for)."""
    return [
        (tr("Masthead"), tr("across the top"),
         tr("ChromIQ's name in the middle. On the LEFT three buttons that act "
            "on the whole app: “Open Project”, “Open Chart File (.ti2)” "
            "(open a chart there and Create Chart, Print Chart and Measure "
            "all show it) and “Close Project”. On the RIGHT “Tools”, "
            "“Preferences” and “?”, which opens this window. The buttons on "
            "the left are unavailable while a measurement is running.")),
        (tr("Profile-run bar"), tr("in the middle of the masthead"),
         tr("The most important control in ChromIQ: it decides what every tab "
            "acts on. “Profile run”, “Run type”, “Verification”, an ⓘ, and the "
            "“Restore Used Chart”, “Duplicate” and “Delete” buttons.")
         + " " + _run_list_sentence()),
        (tr("Location being edited"), tr("just under the Profile-run bar"),
         tr("A small folder symbol and the exact folder the next action will "
            "write to. When you are not sure where something will land, read "
            "this line. A click on a folder name opens that folder, and the "
            "symbol opens your ChromIQ folder.")),
        (tr("The five tabs"), tr("under the masthead"),
         tr("1. Create Chart · 2. Print Chart · 3. Measure · 4. Build Profile · "
            "5. Check & Refine, numbered in the order you use them. (Tab 4 is "
            "called “Calibration & Profiling” when “Enable calibration options” "
            "is on in Preferences.)")),
        (tr("Options panel"), tr("the left of every tab"),
         tr("The settings for that step, arranged in modules you switch with "
            "the buttons at the top of the tab: GUIDED asks fewer questions, "
            "MANUAL shows every setting. On a verification run, Create Chart "
            "adds FROM PROFILE GAMUT (a check chart built from colours your "
            "finished profile promises it can print) and opens on it.")),
        (tr("Preview"), tr("the right of most tabs"),
         tr("The chart pages and, during a measurement, what you have read so "
            "far. Check & Refine shows your profile's range of colours in 3D "
            "instead, and Build Profile has no preview.")),
        (tr("Log"), tr("the bottom left of every tab"),
         tr("What ChromIQ and ArgyllCMS are doing, and the full path of every "
            "file written. The first place to look when something surprises "
            "you.")),
        (tr("Tools"), tr("the masthead, or {keys}").format(keys=keys_for("tools")),
         tr("Stand-alone tools in seven groups: measurements, charts and patch "
            "sets, scanner and camera, i1Profiler interchange, profiles, "
            "instruments, and language.")),
    ]


# ---------------------------------------------------------------------------
# 2. The five steps
# ---------------------------------------------------------------------------

def _steps() -> "list[tuple[str, str]]":
    return [
        (tr("1. Create Chart"),
         tr("Make the sheet of colour patches you are going to print. Type a "
            "name for the profile project, choose your instrument and paper, "
            "and press “Generate Chart”, or take a ready-made chart: click the "
            "icon that looks like a small list, to the right of the heading "
            "“Create test chart”. To design the colours yourself, use Tools ▸ "
            "Charts & patch sets ▸ “Edit / create chart patch set”. That first "
            "build also creates the project folder.")),
        (tr("2. Print Chart"),
         tr("Print every page, without a profile. On a Mac, leave the colour "
            "settings as they are: ChromIQ sets them itself. If a Windows print "
            "dialog opens, switch the printer's own colour adjustment off in "
            "the printer's Properties window. If something changed the colours "
            "on the way to the paper, your measurements would describe that "
            "change too, and not only your printer.")),
        (tr("3. Measure"),
         tr("Let the print dry, connect your instrument, and press “Start "
            "Measurement”. ChromIQ shows you which strip to read and marks "
            "each one off as it arrives. “Each patch shows:” chooses between "
            "“Expected & measured (split)”, “Expected colour only” and "
            "“Measured colour only”, and “Show only measured patches” hides "
            "the rest; the progress bar above the preview follows the chart "
            "to completion.")
         # Knut, #202 5952802491: when to start sliding, on every card that
         # walks through measuring.
         + " " + tr("With an instrument that reads strips, start sliding when "
                    "you hear the beep, not at the press of its button.")
         # Knut, #182 5980576263: red and yellow, in one sentence each.
         + " " + tr("A patch outlined in red may be a misread: read it again. One "
                    "outlined in yellow is confirmed as real: keep it.")
         # 2026-12-02: the Betas' steps, only while one is on (§9).
         + _beta_measure_pointer()),
        (tr("4. Build Profile"),
         tr("Turn the measurements into an ICC profile with “Build Profile”, "
            "then install it if you want to use it straight away.")),
        (tr("5. Check & Refine"),
         tr("See how accurate the profile is. If ChromIQ finds strips that look "
            "misread, measure them again and build the profile once more.")),
    ]


# ---------------------------------------------------------------------------
# 3. More than one way to do most things
# ---------------------------------------------------------------------------

def _alternatives() -> "list[tuple[str, str]]":
    return [
        (tr("Open a project"),
         tr("“Open Project” at the top left of the window, and choose the "
            "“project.json” file inside the profile's own folder under your "
            "ChromIQ folder, or just pick the folder itself. Or open a chart "
            "that lives inside a project folder, which adopts that project. Or "
            "start ChromIQ, which reopens the last project you used, provided "
            "“Restore last session on launch” is enabled in Preferences ▸ "
            "General.")),
        (tr("Open an existing chart"),
         tr("“Open Chart File (.ti2)” at the top left of the window: it opens "
            "the chart for the whole app, so Create Chart, Print Chart and "
            "Measure all show it. Or Create Chart ▸ “Load patch set” for an "
            "Argyll .ti1 or an i1Profiler set. Choosing a Profile run that "
            "already has a chart opens that one.")),
        (tr("Put a chart into a particular run"),
         tr("Set “Profile run” first, then generate. If you load a chart file "
            "instead, ChromIQ asks where it should go: a new run, replacing "
            "the run, or replacing only the chart and keeping your "
            "measurement.")),
        (tr("Add to a measurement instead of replacing it"),
         tr("Tick “Refine / resume existing measurement (-r)” before you "
            "start, use “Re-read Individual Strips” for particular strips, or "
            "press “Continue Measurement” if you stopped part-way.")),
        (tr("Bring in a measurement from another program"),
         tr("The Measure tab's IMPORT module, which files it into the run "
            "chosen in the Profile-run bar. Or Tools ▸ “Convert i1Profiler → "
            "TI3”, or browse for a .ti3 file on Build Profile or Check & "
            "Refine.")),
        (tr("Check a profile"),
         tr("Check & Refine ▸ “Analyse Profile Quality”, a verification run "
            "with its measurement report, or the independent checks under "
            "Tools ▸ Profiles.")),
        (tr("Read a few patches without a chart"),
         tr("Tools ▸ “Read single patches”.")),
        (tr("Find your files"),
         tr("The line with the folder symbol under the Profile-run bar (a "
            "click opens the folder), the reveal-folder button, the log "
            "(which names every file written), or the “Where are my files?” "
            "help card in this window.")),
    ]


# ---------------------------------------------------------------------------
# 4. Trying again, and what is kept
# ---------------------------------------------------------------------------

def _keeping() -> "list[tuple[str, str]]":
    return [
        (tr("Try again without losing what you have"),
         tr("Set “Profile run” to “New run” before you build a new chart. Your "
            "earlier run keeps its own chart, measurement and profile. To "
            "build on what you already have rather than start over, use "
            "“← Use as Pre-conditioning”. This button is in the window that "
            "appears when you have built or checked a profile. A new run is "
            "for the same paper "
            "with other settings. For another paper, make a new project.")),
        # docs/design/per_target_settings.md §2.2, confirmed by Knut and
        # Sebastian on 2026-09-10: the second of the two things he asked for is
        # that this fact be readable BEFORE it bites, not only in the red line
        # that appears once it has.
        (tr("A setting reaches your chart only when you press Generate Chart"),
         tr("Choosing a Profile run, or a Run type, puts that target's own "
            "chart back on screen together with the settings it was made with. "
            "Anything you changed in Create Chart and did not build is "
            "replaced at that moment, and the same happens when you close the "
            "project. So press “Generate Chart” first: that is what writes "
            "what is on screen into the chart. A red line appears above the "
            "button whenever the settings showing are not yet in this run's "
            "chart.")),
        (tr("Replacing keeps a copy"),
         tr("Replacing a chart, or generating a new one over an old one, moves "
            "what it displaces into an “old” folder inside the run. Nothing is "
            "lost, and ChromIQ tells you before it happens.")),
        (tr("Deleting can be undone"),
         tr("A Delete moves the files to your {trash}, so you can open it and "
            "put them back if you change your mind. ChromIQ does not keep a "
            "second copy inside the project, and the space on your disk comes "
            "back once you empty the {trash}. Every Delete window says exactly "
            "what will go before you confirm, and Cancel is always the button "
            "that is ready to press.").format(trash=trash_name())),
        (tr("Your measurements are the irreplaceable part"),
         tr("A chart can be generated again in seconds; a measurement is real "
            "ink on real paper and cannot be. ChromIQ warns you before "
            "anything would overwrite one.")),
        (tr("“Duplicate” is the safe way to carry on"),
         tr("When you want to measure a chart again, build a different profile "
            "from readings you already have, or give your verification runs a "
            "different chart, duplicate the run first. It makes a new run "
            "holding a copy of the chart, the measurement and the profile, and "
            "leaves the run you started from exactly as it is, so you can try "
            "something without putting the work behind it at risk.\n\n"
            "It needs a complete chart to copy: the patch list (.ti1), the "
            "laid-out chart (.ti2), the layout recipe (.channels.json) and at "
            "least one printed page (.tif). If the button is greyed, hover it: "
            "the tooltip names which of the four this run is missing.")),
        (tr("Why re-creating a chart mid-run is worth avoiding"),
         tr("A run is meant to hold one chart, the measurement of that chart, "
            "and the profile built from it. Re-create the chart after "
            "measuring and those three stop describing each other: the "
            "measurement refers to a sheet you no longer have, and any "
            "verification run checked against the old profile is no longer "
            "comparing like with like. Duplicate the run instead, and change "
            "the chart in the copy.")),
    ]


def _verifying() -> "list[tuple[str, str]]":
    """The 4.0 headline, as a short chapter of its own (Knut, 2026-08-11:
    the guide must cover starting a project, making a profile AND verifying
    it). The full walkthrough lives in its own card; this is the overview."""
    return [
        (tr("Why check at all"),
         tr("A profile describes how your printer behaved on the day you "
            "measured. Ink ages, paper batches differ, printheads change. A "
            "check tells you whether the profile still holds, with numbers "
            "instead of a feeling.")),
        (tr("The short version"),
         tr("A verification always checks a finished profile, so you need the "
            "one you built in step 4 first. Set “Run type” in the Profile-run "
            "bar to “Verification”. Create Chart opens on the “From profile "
            "gamut” module: generate that chart, print it from the Print Chart "
            "tab (ChromIQ chooses the right way by itself), let it dry, and "
            "measure it on the Measure tab. The result is filed by date, and "
            "the Measurement Report shows how close every colour landed and, as "
            "checks accumulate, how the profile holds up over time.")),
        (tr("Where to read more"),
         tr("The help card “Check a finished profile (verification run)” in this "
            "window walks it step by step; the Dictionary entry “Which "
            "verification should I use? (the three ways)” compares the three "
            "kinds of check and when each one is the right tool.")),
    ]


def _files_overview() -> str:
    """Three sentences, not the folder tree — the tree has its own card."""
    return tr(
        "Everything lives under one folder per project (named after your "
        "project), with one folder per run inside it, each run holding its own "
        "chart, measurement, profile and reports, and dated verification checks "
        "in their own folders. Whatever you replace moves into a dated “old” "
        "folder rather than being deleted. The line with the folder symbol "
        "under the Profile-run bar always shows the exact folder the next "
        "action writes to, and the help card “Where are my files?” in this "
        "window walks the whole folder tree in plain language.")


def _outro() -> str:
    return tr(
        "Almost every setting has an ⓘ beside it that explains that setting in "
        "full, with the consequences of getting it wrong. If something looks "
        "wrong, the log at the bottom left is the first place to look: it names "
        "every file ChromIQ writes.")


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

def _chapters() -> "list[tuple[str, str]]":
    """(key, translated title) for every chapter, in reading order — the one
    list the index, the links and the section renderer all share, so a chapter
    added later appears in the index automatically."""
    return [
        ("areas",    tr("Finding your way around")),
        # Knut's example-workflow diagram (2026-08-12), placed exactly where
        # he asked: after the tour, before the step-by-step — so the two
        # sections that follow read as the diagram's left and right columns.
        ("workflow", tr("An example workflow, and where its files land")),
        ("steps",    tr("Your first profile, start to finish")),
        ("verify",   tr("Checking the profile you built (verification)")),
        ("files",    tr("Where your files live")),
        ("alts",     tr("More than one way to do most things")),
        ("keeping",  tr("Trying again, and what is kept")),
    ]


def getting_started_sections() -> "list[tuple[str | None, str]]":
    """The card as (chapter_key, html) blocks.

    The Welcome window renders each block as its own widget, so the index —
    one numbered line per chapter, each a link (Knut, beta.4: *"each line is
    a link to jump to the section in question further down"*) — can scroll
    straight to the chapter it names. Keys are ``gs:<chapter>``; the intro
    and outro carry no key.
    """
    def esc(s: str) -> str:
        return html.escape(s, quote=False)

    sections: "list[tuple[str | None, str]]" = []

    from ui.styles import SPEC_MAGENTA
    from ui.theme import colour_links
    # the Welcome window's magenta, not Qt's default link blue (2026-12-13)
    index_lines = colour_links("".join(
        f"<a href=\"gs:{key}\">{i}. {esc(title)}</a><br>"
        for i, (key, title) in enumerate(_chapters(), start=1)), SPEC_MAGENTA)
    sections.append((None, "\n".join([
        f"<p>{esc(tr("ChromIQ turns a printed sheet of colour patches into an "
                     "ICC profile for your printer. The whole job is five "
                     "steps, the tabs are numbered in that order, and once a "
                     "profile is built, ChromIQ can check how good it really "
                     "is, and keep checking over time."))}</p>",
        f"<p><b>{esc(tr('What is in this guide'))}</b></p>"
        f"<p>{index_lines}</p>",
        "<p>" + esc(tr("Every topic here has a deeper help card in this window "
                       "(this guide names the right one as it goes), and every "
                       "term of art has a plain-language entry under "
                       "“Dictionary and terminology”.")) + "</p>"])))

    titles = dict(_chapters())

    areas = [f"<h3>{esc(titles['areas'])}</h3>"
             # exactly ONE empty line before the table — a plain <br> here
             # stacked with the heading's own margin into two or three
             # (Sebastian, beta.5 check 6 follow-up)
             "<p style='font-size:6px; margin:0'>&nbsp;</p>",
             "<table cellpadding='4' cellspacing='0'>",
             "<tr><th align='left'>%s</th><th align='left'>%s</th>"
             "<th align='left'>%s</th></tr>" % (
                 esc(tr("Area")), esc(tr("Where")),
                 esc(tr("What it is for")))]
    for area, where, what in _areas():
        areas.append(f"<tr><td><b>{esc(area)}</b></td><td>{esc(where)}</td>"
                     f"<td>{esc(what)}</td></tr>")
    areas.append("</table>")
    sections.append(("areas", "\n".join(areas)))

    def _rows_section(key: str, rows, lead: str = "") -> "tuple[str, str]":
        out = [f"<h3>{esc(titles[key])}</h3>"]
        if lead:
            out.append(f"<p>{esc(lead)}</p>")
        for title, body in rows:
            out.append(f"<p><b>{esc(title)}</b><br>{esc(body)}</p>")
        return key, "\n".join(out)

    # The example-workflow chapter: a short read-me for the diagram, which
    # the Welcome window inserts right below this block (the picture itself
    # is not HTML — it is Knut's SVG, rendered crisp at the window's scale).
    sections.append(("workflow", "\n".join([
        f"<h3>{esc(titles['workflow'])}</h3>",
        "<p>" + esc(tr(
            "The picture below shows one complete project exactly as it lands "
            "on your disk. The example profiles one printer and one "
            "paper in three variants, with another print quality or another "
            "instrument: each variant is its own profile run, "
            "and each run has its profiling steps on the left and its repeated "
            "dated checks on the right. Every tag ending in a slash (runs/, "
            "run1/, verifications/) is a real folder inside your working "
            "folder, so each action in the picture also shows you where its "
            "results go.")) + "</p>",
        "<p>" + esc(tr(
            "The next two sections walk through the picture's left and right "
            "columns step by step, and the help card “Where are my files?” "
            "lists which files each step writes. Only the folder names and "
            "dates in the picture stay in English: they are the real names on "
            "your disk.")) + "</p>"])))

    sections.append(_rows_section("steps", _steps(), lead=tr(
        "These are the five boxes of the picture's left-hand column (Profile "
        "run: run 1, Run type: Profiling) in the same order, with the details "
        "the picture leaves out.")))
    sections.append(_rows_section("verify", _verifying(), lead=tr(
        "This is the picture's right-hand column: one FROM PROFILE GAMUT chart "
        "made per run, then dated checks that repeat over time. Each check "
        "lives in its own dated folder under verifications/, and the "
        "Measurement Report gathers them all into one trend.")))
    sections.append(("files", f"<h3>{esc(titles['files'])}</h3>"
                              f"<p>{esc(_files_overview())}</p>"))
    sections.append(_rows_section("alts", _alternatives()))
    sections.append(_rows_section("keeping", _keeping()))
    sections.append((None, f"<p>{esc(_outro())}</p>"))
    return sections


def getting_started_html() -> str:
    """The card body as one HTML string (anywhere that shows it whole)."""
    return "\n".join(html_block for _key, html_block
                     in getting_started_sections())


def getting_started_body() -> str:
    """Plain-text form, for anywhere that cannot show rich text."""
    lines = [tr("ChromIQ turns a printed sheet of colour patches into an ICC "
                "profile for your printer. The whole job is five steps, the "
                "tabs are numbered in that order, and once a profile is built, "
                "ChromIQ can check how good it really is, and keep checking "
                "over time."), ""]
    lines.append(tr("Finding your way around"))
    for area, where, what in _areas():
        lines.append(f"  {area} ({where}) — {what}")
    lines.append("")
    for heading, rows in ((tr("Your first profile, start to finish"), _steps()),
                          (tr("Checking the profile you built (verification)"),
                           _verifying()),
                          (tr("More than one way to do most things"),
                           _alternatives()),
                          (tr("Trying again, and what is kept"), _keeping())):
        lines.append(heading)
        for title, body in rows:
            lines.append(f"  {title} — {body}")
        lines.append("")
    lines.append(tr("Where your files live"))
    lines.append(f"  {_files_overview()}")
    lines.append("")
    lines.append(_outro())
    return "\n".join(lines)
