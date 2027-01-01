# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""The help cards' notes about the Betas, each shown only while its switch is on.

Knut, 2026-12-01: the cards carry the steps that differ by instrument (dual
scan, i1iO table, the other instrument Betas). `docs/adding_an_instrument.md`
§9: a Beta switch that is off changes nothing, in every list, window and
file; the help window is one of them. So every Beta sentence on the cards is
asked for HERE, at the moment a card is shown or printed, and each answers
``None`` (or leaves its sentence out) while its switch is off. With every
Beta off the cards read as 4.3.87 did, apart from the corrections that are
true for everybody (`tests/test_help_cards_beta_notes_follow_their_switch.py`).

A note is a ``(heading, body)`` pair; a LIVE note is a function returning one
or ``None``. `ui.dialogs.welcome_dialog` keeps live notes in its card steps
and resolves them through :class:`LiveNotes` each time the steps are read, so
a reader of ``step[3]`` (the window, the printed card, a test) only ever sees
the notes that are shown.

The switches are read the way the app reads them: the instrument Betas through
their latched ``*_enabled()`` (restart-to-apply), the two measurement-condition
settings (no Betas any more) from Preferences (read at every Start). Any trouble reading one answers
"off": the help must never fail on a setting.
"""
from __future__ import annotations

# Where each note comes from (Knut, 2026-12-01, 13:56 and 13:57):
#
# *"Identify exactly where the workflow has unique steps for particular cases
# (dual scan, i1iO table, other instrument Betas) and add them to the existing
# cards"*, and the Calibration Complete window's steps, which differ per
# instrument, must agree with the cards. Basti: no card of its own for any
# instrument. So each case is one closed note, shared by every card that
# measures, written from the texts the app itself shows at that moment:
#
# * the hand instruments: `ui/ti2_loader.py` (measurement_instructions_html,
#   patch_measurement_instructions_html) and M-CAL-DONE-UNDERLAY,
#   M-CAL-DONE-STEPS-PATCH-SPECTROSCAN;
# * the i1Pro 2 dual scan: M-CAL-DONE-DUAL-STEPS, M-DUAL-CAL-TILE and
#   `docs/design/i1pro2_dual_scan.md` §2, §16;
# * the conditions' files: `workflow/i1pro3_conditions.py`,
#   `core/file_manager.Run.condition_ti3` / `dual_pass_record`;
# * the i1iO table: M-I1IO-DRIVE-PREPARE, -CAL-PLACE, -SHEET-LAID, -AIM-*,
#   -GO, -DONE and the 2026-12-01 redesign of `i1io_table_support.md`;
# * the i1iSis, the Barbieri and the FD-9: M-ISIS-NOT-YET, M-BARBIERI-STEPS,
#   M-FD9-INSERT-SHEET, M-FD9-NO-ADDRESS.
#
# When one of those texts changes, the note that repeats it changes with it
# (`tests/test_help_cards_have_the_instrument_steps.py`).

from typing import Callable, Iterator, Optional, Sequence

from core.i18n import tr

Note = "tuple[str, str]"

#: every switch the cards ask about, by the short name the notes use
BETAS: "tuple[str, ...]" = ("i1io", "isis", "barbieri", "fd9")
#: the Betas that change how an instrument is used (not only which files)
INSTRUMENT_BETAS: "tuple[str, ...]" = ("i1io", "isis", "barbieri",
                                       "fd9")


def _settings():
    from core.settings import AppSettings
    return AppSettings()


def _conditions_on() -> bool:
    from workflow import i1pro3_conditions
    return i1pro3_conditions.stored_value(_settings())


def _dual_on() -> bool:
    from workflow.dual_scan import session
    return session.switched_on(_settings())


def _table_on() -> bool:
    from workflow.i1io.support import i1io_enabled
    return i1io_enabled()


def _isis_on() -> bool:
    from workflow.isis.support import isis_enabled
    return isis_enabled()


def _barbieri_on() -> bool:
    from workflow.barbieri.support import barbieri_enabled
    return barbieri_enabled()


def _fd9_on() -> bool:
    from workflow.fd9.support import fd9_enabled
    return fd9_enabled()


def _bw_mode_on() -> bool:
    from workflow.bw_mode.support import enabled
    return enabled()


# "bw_mode" is not in BETAS: it has no steps of its own at the instrument.
_READERS: "dict[str, Callable[[], bool]]" = {
    "bw_mode": _bw_mode_on,
    "conditions": _conditions_on, "dual": _dual_on, "i1io": _table_on,
    "isis": _isis_on, "barbieri": _barbieri_on, "fd9": _fd9_on,
}


def beta_on(name: str) -> bool:
    """Whether the Beta *name* (one of :data:`BETAS`) is switched on; "dual" and
    "conditions" (no Betas any more): the i1Pro 2 dual scan is not "Off", an
    i1Pro 3 saves M0, M1 and M2."""
    try:
        return bool(_READERS[name]())
    except Exception:  # noqa: BLE001 - the help must never fail on a setting
        return False


def any_on(names: "Sequence[str]" = INSTRUMENT_BETAS) -> bool:
    return any(beta_on(n) for n in names)


def _ui(label: str) -> str:
    """A UI label as the user sees it in this language, on one line."""
    return " ".join(tr(label).split())


def _beta_page() -> str:
    """Where a Beta is switched on. Through tr() by its name, so that the
    catalogues keep it: 4.3.137 took it for unused and every note said
    "Preferences > Beta" in English."""
    return tr("Preferences > Beta")


def _label(label: str) -> str:
    """A UI label without its trailing colon (any language's)."""
    return _ui(label).rstrip(" :：")


# ---------------------------------------------------------------------------
# The resolver
# ---------------------------------------------------------------------------

def resolve(note) -> "Optional[tuple[str, str]]":
    """A plain note as it is; a live note asked now."""
    if callable(note):
        return note()
    return note


class LiveNotes(Sequence):
    """A step's notes, live ones asked each time they are read: iterating,
    indexing, ``len`` and ``in`` all see only the notes that are shown."""

    def __init__(self, notes: "Sequence") -> None:
        self._notes = tuple(notes)

    def _shown(self) -> "tuple[tuple[str, str], ...]":
        out = []
        for n in self._notes:
            got = resolve(n)
            if got is not None:
                out.append(got)
        return tuple(out)

    def __iter__(self) -> "Iterator[tuple[str, str]]":
        return iter(self._shown())

    def __len__(self) -> int:
        return len(self._shown())

    def __getitem__(self, i):
        return self._shown()[i]

    def __add__(self, other):
        return LiveNotes(self._notes + tuple(other))

    def __repr__(self) -> str:
        return f"LiveNotes({self._shown()!r})"


def live_step(step):
    """*step* with its notes made live, when any of them is a live note."""
    if len(step) > 3 and any(callable(n) for n in step[3]):
        return tuple(step[:3]) + (LiveNotes(step[3]),) + tuple(step[4:])
    return step


class LiveGlossary(list):
    """The glossary: an entry's definition may be a function, asked each time
    the list is read (a Beta's sentence is added only while it is on)."""

    def _resolved(self, entry):
        term, definition = entry
        return (term, definition() if callable(definition) else definition)

    def __iter__(self):
        return (self._resolved(e) for e in list.__iter__(self))

    def __getitem__(self, i):
        got = list.__getitem__(self, i)
        if isinstance(i, slice):
            return [self._resolved(e) for e in got]
        return self._resolved(got)


# ---------------------------------------------------------------------------
# The notes
# ---------------------------------------------------------------------------

def instrument_steps_note() -> "tuple[str, str]":
    """How each instrument reads the chart (no Beta: every user's
    instruments), with one line pointing at the Beta notes while one is on."""
    body = tr(
        "After the calibration, the “Calibration Complete” window shows the "
        "steps for your instrument, and the log below keeps them. In short:\n"
        "• i1Pro, i1Pro 2, i1Pro 3 and i1Pro 3 Plus: take the instrument off "
        "its base and put it on the white paper just before the strip's first "
        "patch. Press and hold its button, and slide it along the whole strip "
        "at an even speed.\n"
        "• ColorMunki, i1Studio and ColorChecker Studio: turn the dial to the "
        "measurement position, then press, hold and slide in the same way.\n"
        "• CR30: take the magnetic cap off first. Stand the CR30 on the patch "
        "highlighted in the preview and press its button. ChromIQ moves on to "
        "the next patch by itself.\n"
        "• The ColorMunki family and the CR30 have no reading board of their "
        "own, so lay the chart on a white, even surface that nothing shows "
        "through, such as a stack of white paper.\n"
        "• SpectroScan, reading the whole sheet: ChromIQ asks you to place "
        "each sheet on the table, and the table finds and reads every patch "
        "by itself.\n"
        "• SpectroScan, in patch-by-patch mode: the table does not move by "
        "itself. Bring the measuring head over the highlighted patch and "
        "press Return; the table lowers the head and takes the reading.\n"
        "• Patch by patch with a hand-held instrument: put it on the "
        "highlighted patch and press its button once. There is no sliding.")
    if any_on(BETAS):
        body += "\n" + tr("The Betas you switched on in {where} have notes "
                          "of their own below.").format(
            where=_beta_page())
    return (tr("How your instrument reads the chart"), body)


def dual_scan_note() -> "Optional[tuple[str, str]]":
    if not beta_on("dual"):
        return None
    return (tr("X-Rite i1Pro 2, M1 and M2: two passes for each strip"),
            tr("An i1Pro 2 measures M1 and M2 with a dual scan: you read "
               "every strip twice. It starts when you choose M1 or M2 under "
               "“{filter}” in the MANUAL module. With M0, and in GUIDED, each "
               "strip is read once. You can change this in {where}, under "
               "“{dual}”: with “{always}”, every strip is read twice.\n"
               "1. Calibration: leave the instrument on its white tile until "
               "ChromIQ says the calibration is complete. The tile is read "
               "with the lamp and then with the UV light.\n"
               "2. Put the i1Pro 2 on the ruler (the guide it slides along), "
               "on the white paper just before the strip's first patch. "
               "Without the ruler only M0 is measured.\n"
               "3. Pass 1, with the lamp: press and hold the button, start "
               "sliding when you hear the beep, and let go of the button on "
               "the white paper after the last patch.\n"
               "4. Pass 2, with the UV light: ChromIQ asks for pass 2 of 2. "
               "Do not lift the instrument. Press and hold the button again "
               "and read the same strip once more, from the white paper at "
               "one end to the white paper at the other, in either "
               "direction.\n"
               "5. If pass 1 was not read, ChromIQ does not ask for pass 2. "
               "Press the button on the instrument once, without sliding "
               "(ChromIQ uses nothing from that press), then read pass 1 "
               "again.\n\n"
               "Between the two passes of a strip, ChromIQ waits for the "
               "button press and for nothing else: f, b, n and a click in "
               "the preview do not move the reader, a calibration (K) starts "
               "after pass 2, and d, Esc and q wait until you have pressed. "
               "Patch by patch, each press reads the patch twice, first with "
               "the lamp and then with the UV light: keep the instrument "
               "still until both readings are taken.").format(
                dual=_ui("Save M0, M1 and M2: X-Rite i1Pro 2"),
                where=_ui("Preferences > Measurement"), always=_ui("Always"),
                filter=_ui("Spectral filter type (-F)")))


def conditions_note() -> "Optional[tuple[str, str]]":
    keeps, dual = beta_on("conditions"), beta_on("dual")
    if not keeps and not dual:
        return None
    first = []
    if keeps:
        first.append(tr(
            "An i1Pro 3 measures in the condition chosen under "
            "“{filter}”, or in M0 while that row is off. With “{keep}” "
            "set to “{always}” in {where}, it keeps all three, M0, M1 and M2, "
            "from one scan.").format(
                filter=_ui("Spectral filter type (-F)"),
                keep=_ui("Save M0, M1 and M2: X-Rite i1Pro 3"),
                always=_ui("Always"),
                where=_ui("Preferences > Measurement")))
    if dual:
        first.append(tr("An i1Pro 2 measures M0, M1 and M2 together when it "
                        "reads each strip twice (the dual scan)."))
    lines = [" ".join(first)]
    lines.append(tr("• The run's .ti3 file, named after the project, is the "
                    "measurement, as always, in the condition you chose."))
    if dual:
        lines.append(tr("• After an i1Pro 2 dual scan, the .ti3 always holds "
                        "M0, the lamp pass."))
    lines.append(tr("• The other conditions go into the run's “conditions” "
                    "folder, as two files ending in “-M1.ti3” and “-M2.ti3”. "
                    "Their names start with a number worked out from the "
                    "readings of the .ti3, so they always belong to exactly "
                    "those readings. A verification keeps its own in "
                    "“verifications/conditions”."))
    if dual:
        lines.append(tr("• A dual scan also keeps a record of both passes of "
                        "every strip in the run's “dual_scan” folder."))
    build = tr("• On the Build Profile tab, “{build_from}” chooses the "
               "condition the profile is built from.").format(
        build_from=_ui("Build from"))
    if dual:
        build += " " + tr("After a dual scan it is set to the condition you "
                          "chose, once every strip has both passes.")
    lines.append(build)
    lines.append(tr("You measure the chart once, not once for each "
                    "condition."))
    return (tr("M0, M1 and M2: what is measured, and which file holds it"),
            "\n".join(lines))


def table_note() -> "Optional[tuple[str, str]]":
    """The X-Rite i1iO table, driven by ChromIQ."""
    if not beta_on("i1io"):
        return None
    # 4.3.122: a paragraph of its own, so that the long text's translations stay
    first = tr("An i1Pro of the first generation (Rev A to D) works in the arm "
               "too, since 4.3.122, with the same charts. It gives M0; M1 and M2 "
               "need an i1Pro 2. "
               "A measurement begun with one of them is continued or refined "
               "only with the same one. When you build a profile and merge "
               "in pre-conditioning data the other one read, ChromIQ asks "
               "first.")
    return (tr("X-Rite i1iO table (Beta): the table reads the chart"),
            tr("With “{i1io}” switched on in {where}, ChromIQ drives an i1iO "
               "2 table with an i1Pro 2, in every run type. Make the chart "
               "with “{label}” as the instrument, and keep the side file "
               "ChromIQ writes beside it (its name ends in “.i1io.json”): it "
               "tells the table where every patch and every aiming mark "
               "lies.\n"
               "1. Press “{start}”. The table's questions, what it is doing "
               "and a red Stop appear on the Measure tab. The first time, "
               "ChromIQ explains what it will do and asks you to agree.\n"
               "2. Get ready as the list on the tab says: i1Profiler closed, "
               "the table switched on with the arm at rest over its small "
               "white tile, the arm's height set for your paper, and the page "
               "laid on the table the way it was printed for it.\n"
               "3. The i1Pro 2 calibrates on the table's white tile and stays "
               "in the arm. If you prefer, it can calibrate on its own white "
               "tile instead: ChromIQ asks you once, and {where} keeps the "
               "choice. On the table there is no “Calibration Complete” "
               "window: the table's own pages lead on.\n"
               "4. Aim: push the arm gently by hand until the cross hairs of "
               "its sight sit on the mark the tab names (a corner bracket, "
               "or a corner patch on a chart without aiming marks), then "
               "press Aimed, or the i1Pro 2's own button. Do this for all "
               "three marks.\n"
               "5. Take your hands away when ChromIQ asks. The table reads "
               "the rows by itself, patch by patch while “{pbp}” is ticked "
               "(the default), and the preview marks each row as it is read. "
               "For the next page ChromIQ asks you to lay it and aim again.\n\n"
               "To stop the arm at once, switch the table off at its power "
               "switch: that is always allowed. Every start keeps a folder in "
               "an “i1io-table” folder: in the run's folder, or in its "
               "“verifications” or the project's “cal” folder for those run "
               "types. Its session.log is the diagnostics file ChromIQ asks "
               "you to send if anything was not as you expected. A sheet you "
               "measured on the table in i1Profiler is brought back with the "
               "IMPORT module instead, on a profiling or verification "
               "run.").format(
                i1io=_ui("X-Rite i1iO support (beta)"),
                where=_beta_page(),
                label="i1iO 2 + i1Pro 2",
                start=_ui("Start Measurement"),
                pbp=_ui("Patch-by-patch mode (-p)")) + "\n\n" + first)


def isis_note() -> "Optional[tuple[str, str]]":
    if not beta_on("isis"):
        return None
    return (tr("X-Rite i1iSis (Beta): measured in i1Profiler"),
            tr("With “{isis}” switched on in {where}, ChromIQ offers the "
               "i1iSis as the instrument on the Create Chart tab and lays the "
               "chart out for it. The chart is measured in X-Rite's "
               "i1Profiler, and “{start}” shows the steps. In short: load the "
               "chart file ChromIQ wrote into the run's exports folder (its "
               "name ends in “-i1profiler-isis.txf”) on i1Profiler's Test "
               "Chart page, check the columns, rows and pages it shows, feed "
               "the sheet bar end first against the left guide, and save the "
               "measurement. Then bring it back with the IMPORT module on the "
               "Measure tab. A calibration run has no IMPORT module, so a "
               "calibration chart cannot be brought back this way.").format(
                isis=_ui("X-Rite i1iSis charts (beta)"),
                where=_beta_page(),
                start=_ui("Start Measurement")))


def barbieri_note() -> "Optional[tuple[str, str]]":
    if not beta_on("barbieri"):
        return None
    return (tr("Barbieri Spectro 100xy (Beta): measured in Spectro32"),
            tr("With “{barbieri}” switched on in {where}, ChromIQ offers the "
               "Barbieri as the instrument on the Create Chart tab and lays "
               "the chart out for it. The chart is measured in Barbieri's "
               "program Spectro32, and “{start}” shows the grid numbers to "
               "enter and where to aim the head. Bring back the files "
               "Spectro32 saves (their names end in “_measurements.txt”, one "
               "for each page) with the IMPORT module. Keep the side file "
               "ChromIQ wrote beside the chart (its name ends in "
               "“.barbieri.json”): it says in which order the patches were "
               "read. A calibration run has no IMPORT module, so a "
               "calibration chart cannot be brought back this way.").format(
                barbieri=_ui("Barbieri Spectro 100xy (beta)"),
                where=_beta_page(),
                start=_ui("Start Measurement")))


def fd9_note() -> "Optional[tuple[str, str]]":
    if not beta_on("fd9"):
        return None
    return (tr("Konica Minolta FD-9 (Beta): measured over your network"),
            tr("With “{fd9}” switched on in {where}, ChromIQ offers the FD-9 "
               "as the instrument on the Create Chart tab and lays the chart "
               "out for it. The FD-9 is not plugged in: ChromIQ reaches it "
               "over your network. Type its address once with “{fd9_setup}” "
               "on the Measure tab, press “{start}”, and insert the sheet "
               "when asked: the end with the arrow goes in first, with the "
               "printed side up. The FD-9 reads the chart row by row, and for "
               "the next page ChromIQ asks again.").format(
                fd9=_ui("Konica Minolta FD-9 support (beta)"),
                where=_beta_page(),
                fd9_setup=_ui("FD-9 setup…"),
                start=_ui("Start Measurement")))


def measure_notes() -> tuple:
    """The notes the main measuring step carries after the beep note: how
    each instrument reads, then each Beta with steps of its own (live)."""
    return (instrument_steps_note, dual_scan_note, conditions_note,
            table_note, isis_note, barbieri_note, fd9_note)


def beta_chart_note() -> "Optional[tuple[str, str]]":
    """Create Chart: how the instrument Betas' charts are laid out."""
    table, isis = beta_on("i1io"), beta_on("isis")
    barbieri, fd9 = beta_on("barbieri"), beta_on("fd9")
    if not (table or isis or barbieri or fd9):
        return None
    lines = [tr("With an instrument Beta switched on in {where}, its device "
                "appears in the instrument list here, and ChromIQ lays the "
                "chart out for it.").format(where=_beta_page())]
    if table:
        lines.append(tr(
            "• “{io}” (the X-Rite i1iO table): a landscape chart, as it lies "
            "on the table and as the preview shows it. The strip letters "
            "stand on the left (“{slp}” Left) and the patch numbers along "
            "the top. “T” is the text distance from the top edge, “B” from "
            "the bottom edge and “{sides}” from the left and right edges. "
            "“{aim}” prints corner brackets to aim at, and “{shape}” can be "
            "square or hexagonal (hexagons are read patch by patch "
            "only).").format(
            io="i1iO 2 + i1Pro 2", slp=_label("Strip label position:"),
            sides=_ui("Sides"), aim=_ui("Aiming marks (i1iO)"),
            shape=_ui("Patch shape")))
    if isis:
        lines.append(tr("• “{isis}”: laid out the way i1Profiler lays out its "
                        "charts, with a chart file for i1Profiler in the run's "
                        "exports folder.").format(isis="i1iSis family"))
    for on, device in ((barbieri, "Barbieri Spectro 100xy"), (fd9, "FD-9")):
        if on:
            lines.append(tr("• “{device}”: laid out on the grid the device "
                            "reads, with the marks it needs.").format(
                device=device))
    if table and isis:
        lines.append(tr("For the i1iO table and the i1iSis, a paper the "
                        "device cannot take is printed whole, as sheets with "
                        "thin grey lines. Print them at 100 %, without "
                        "scaling, and cut along the lines: each piece is one "
                        "page of the chart."))
    elif table:
        lines.append(tr("For the i1iO table, a paper the table cannot take is "
                        "printed whole, as sheets with thin grey lines. Print "
                        "them at 100 %, without scaling, and cut along the "
                        "lines: each piece is one page of the chart."))
    elif isis:
        lines.append(tr("For the i1iSis, a paper the device cannot take is "
                        "printed whole, as sheets with thin grey lines. Print "
                        "them at 100 %, without scaling, and cut along the "
                        "lines: each piece is one page of the chart."))
    return (tr("Charts for the instrument Betas"), "\n".join(lines))


def pointer_note(calibration: bool = False) -> "Optional[tuple[str, str]]":
    """For the cards whose measuring step is not the main one: which Betas
    have steps of their own, and where they are. On a calibration card, the
    two that are measured elsewhere say that a calibration cannot import."""
    on = [n for n in INSTRUMENT_BETAS if beta_on(n)]
    if not on:
        return None
    lines = [tr("Some instruments have steps of their own. The card "
                "“{card}” gives each one's steps:").format(
        card=_ui("Measure a chart I already printed"))]
    if beta_on("dual"):
        lines.append(tr("• The i1Pro 2 dual scan reads each strip twice."))
    if "i1io" in on:
        lines.append(tr("• The X-Rite i1iO table reads the chart by itself."))
    if "fd9" in on:
        lines.append(tr("• The FD-9 reads the chart by itself, over your "
                        "network."))
    if "isis" in on:
        lines.append(
            tr("• The i1iSis is measured in i1Profiler. A calibration run "
               "has no IMPORT module, so the i1iSis cannot bring back a "
               "calibration measurement.") if calibration else
            tr("• The i1iSis is measured in i1Profiler and brought back "
               "with IMPORT."))
    if "barbieri" in on:
        lines.append(
            tr("• The Barbieri Spectro 100xy is measured in Spectro32. A "
               "calibration run has no IMPORT module, so the Barbieri cannot "
               "bring back a calibration measurement.") if calibration else
            tr("• The Barbieri Spectro 100xy is measured in Spectro32 and "
               "brought back with IMPORT."))
    return (tr("Measuring with a particular instrument"), "\n".join(lines))


def calibration_pointer_note() -> "Optional[tuple[str, str]]":
    return pointer_note(calibration=True)


def connect_note() -> "tuple[str, str]":
    """"Connect your instrument": found at Start (every user), and how the
    two Betas that read by themselves are reached (only while on)."""
    body = tr("ChromIQ finds it by itself when you press “{start}”, and "
              "first asks you to calibrate it. If the chart was made for "
              "another instrument, ChromIQ tells you before anything is "
              "read.").format(start=_ui("Start Measurement"))
    if beta_on("i1io"):
        body += " " + tr("The X-Rite i1iO table (Beta) is connected the same "
                         "way; its note under “{start}” below has its "
                         "steps.").format(start=_ui("Start Measurement"))
    if beta_on("fd9"):
        body += " " + tr("The FD-9 (Beta) is not plugged in: ChromIQ reaches "
                         "it over your network, at the address you type once "
                         "with “{fd9_setup}” on the Measure tab. Its note "
                         "under “{start}” below has its steps.").format(
            fd9_setup=_ui("FD-9 setup…"), start=_ui("Start Measurement"))
    return (tr("You do not have to choose the instrument"), body)


def verify_import_note() -> "tuple[str, str]":
    body = tr("If the sheet was measured in another program, for example in "
              "i1Profiler, the IMPORT module on this tab files that "
              "measurement in exactly the same way, so it joins the same "
              "history.")
    if beta_on("i1io"):
        body += " " + tr("The X-Rite i1iO table (Beta) needs no import: "
                         "“{start}” drives the table for a verification "
                         "too.").format(start=_ui("Start Measurement"))
    return (tr("Measured somewhere else? Import it"), body)


def verify_mode_note() -> "tuple[str, str]":
    """4.3.76: a verification starts in the profile's measurement mode (every
    user); the dual scan is named only while it is on."""
    if beta_on("dual"):
        body = tr("A verification should be measured the way the profile's "
                  "own readings were measured, so the Measure tab starts on "
                  "that mode: M0, M1 or M2, and for an i1Pro 2 the dual "
                  "scan. A line on the tab names it. You can choose another "
                  "mode: ChromIQ then shows a short warning, and when you "
                  "press “{start}” it asks you once whether to go on.")
    else:
        body = tr("A verification should be measured the way the profile's "
                  "own readings were measured, so the Measure tab starts on "
                  "that mode: M0, M1 or M2. A line on the tab names it. You "
                  "can choose another mode: ChromIQ then shows a short "
                  "warning, and when you press “{start}” it asks you once "
                  "whether to go on.")
    return (tr("The check starts in the profile's measurement mode"),
            body.format(start=_ui("Start Measurement")))


def table_reread_note() -> "Optional[tuple[str, str]]":
    if not beta_on("i1io"):
        return None
    return (tr("Re-reading on the X-Rite i1iO table (Beta)"),
            tr("On the table, “{start}” reads only the patches on the list, "
               "and every other reading stays as it is.").format(
                start=_ui("Start Measurement")))


def dual_reread_note() -> "Optional[tuple[str, str]]":
    if not beta_on("dual"):
        return None
    return (tr("Re-reading a dual scan measurement"),
            tr("A measurement made with the i1Pro 2 dual scan is read again "
               "with two passes for each strip, whatever is chosen now: a "
               "measurement goes on the way it was started."))


# ---------------------------------------------------------------------------
# The sentences added to other texts
# ---------------------------------------------------------------------------

def modes_glossary_tail() -> str:
    """After the glossary's "Measurement modes (M0/M1/M2)": which instruments
    can be set to a mode (every user), and what keeps all three."""
    dual = beta_on("dual")
    out = (tr("Most instruments measure in M0, their own lamp without a "
              "filter. The i1Pro 3 can be set to M1 or M2 under “{filter}” on "
              "the Measure tab, and a SpectroScan accepts the filters chosen "
              "there. An i1Pro 2 measures M1 and M2 when you choose one of "
              "them there: it then reads each strip twice (the dual scan). "
              "Other instruments, such as the first i1Pro and the ColorMunki, "
              "refuse a choice in that row.") if dual else
           tr("Most instruments measure in M0, their own lamp without a "
              "filter. The i1Pro 3 can be set to M1 or M2 under “{filter}” on "
              "the Measure tab, and a SpectroScan accepts the filters chosen "
              "there. Other instruments, such as the i1Pro 2 and the "
              "ColorMunki, refuse a choice in that row.")).format(
        filter=_ui("Spectral filter type (-F)"))
    if beta_on("conditions"):
        out += " " + tr("With “{keep}” set to “{always}” in {where}, an i1Pro 3 "
                        "keeps all three from one measurement.").format(
            keep=_ui("Save M0, M1 and M2: X-Rite i1Pro 3"),
            always=_ui("Always"),
            where=_ui("Preferences > Measurement"))
    if dual or beta_on("conditions"):
        out += " " + tr("The help card “{card}” says which file holds "
                        "which.").format(
            card=_ui("Measure a chart I already printed"))
    return out


def import_glossary_tail() -> str:
    """After the glossary's IMPORT entry: the two Betas measured elsewhere."""
    out = []
    if beta_on("isis"):
        out.append(tr("With the i1iSis Beta on, it also takes i1Profiler's "
                      "measurement of an i1iSis chart."))
    if beta_on("barbieri"):
        out.append(tr("With the Barbieri Beta on, it also takes the files "
                      "Spectro32 saves for a Barbieri Spectro 100xy chart."))
    return (" " + " ".join(out)) if out else ""


def getting_started_measure_tail() -> str:
    """Getting started, step 3: the pointer, only while a Beta is on."""
    if not any_on(BETAS):
        return ""
    return " " + tr("The Betas you switched on in {where} have steps of "
                    "their own: see the card “{card}”.").format(
        where=_beta_page(),
        card=_ui("Measure a chart I already printed"))


def _picture_tool() -> str:
    return f"{_ui('Tools')} > {_ui('Prepare black and white pictures')}"


def bw_mode_note() -> "Optional[tuple[str, str]]":
    """Create Chart: the whole way of the black and white mode Beta."""
    if not beta_on("bw_mode"):
        return None
    return (tr("Black and white pictures (Beta): a chart and a profile of "
               "their own"),
            tr("With “{switch}” switched on in {where}, ChromIQ corrects the "
               "greys your printer makes in its own black and white mode. The "
               "whole way:\n"
               "1. Create Chart: click “Manual” and choose a chart from the "
               "group “Black and white mode” in the Presets list. ChromIQ "
               "creates it at once. If the project has no name yet, it asks "
               "for one first.\n"
               "2. Print it from your picture program, in your printer's "
               "black and white mode. Print Chart shows the steps. Write the "
               "settings on the sheet.\n"
               "3. Let the ink dry, then measure the chart as usual.\n"
               "4. Build Profile: copy the settings you wrote on the sheet "
               "into the fields and click “Build Profile”. The window that "
               "opens says how far the greys were off.\n"
               "5. {tool}: save corrected copies of your pictures and print "
               "those, on the same paper and with the same settings as the "
               "chart. Or install the profile for your picture program "
               "(“Install Profile” on the Build Profile tab). Use one way or "
               "the other, never both. You can come back to this step at any time, without a "
               "new chart.").format(
                switch=_ui("Pictures in the printer's own black and white "
                           "mode (beta)"),
                where=_beta_page(), tool=_picture_tool()))


def bw_mode_action_rows() -> "list[tuple[str, list[str]]]":
    """"Overview of Main Actions": its row, only while the Beta is on."""
    if not beta_on("bw_mode"):
        return []
    return [(tr("Print pictures in the printer's own black and white mode "
                "(Beta)"), [
        tr("{tool} saves corrected copies of your pictures. You print those "
           "in your picture program.").format(tool=_picture_tool()),
        tr("No black and white profile yet: in Create Chart click “Manual”, "
           "choose a chart from the group “Black and white mode” in the "
           "Presets list, print and measure it, then click “Build Profile”."),
    ])]


def main_action_routes() -> "list[str]":
    """"Measure a chart": the routes of the two Betas that read by
    themselves, only while on."""
    out = []
    if beta_on("i1io"):
        out.append(tr("The X-Rite i1iO table (Beta): “Start Measurement” "
                      "drives the table."))
    if beta_on("fd9"):
        out.append(tr("The FD-9 (Beta): “Start Measurement” drives the "
                      "FD-9."))
    return out
