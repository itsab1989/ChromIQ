"""The windows a measurement can raise, and the sound each one plays.

Knut asked for this as a table the user can actually read (#131, 2026-07-27),
then for row 1 to be given in full (2026-07-28), and then — after the completion
audit — for it to be checked against what the code actually does
(*"ensure that the help text in the preferences sounds tab … is updated and
correct"*, 2026-07-28).

That check found three things, all fixed here:

* a row named a window by a name it does not have (**Instrument busy** — the
  window is called *Instrument Not Available*);
* a row called **Instrument error (other)** stood for four separate windows the
  user can actually meet, and named none of them;
* the **Averaging Failed** window was missing, because it had no sound at all —
  now it has one.

**The HTML is built from the rows.** It used to be a second copy of the same
table, written out by hand, so the two could disagree — which is exactly the
kind of fault Knut asked me to look for. There is now one source.

Sound names are the ones in Preferences → Sounds, never the internal
identifiers.
"""
from __future__ import annotations

import html

from core.i18n import tr

#: (window, reading mode, Preferences sound label)
WINDOW_ROWS = [
    (tr("Strip read failed"), tr("Strip reading"),
     tr("Slow down, or Strip read failed — ChromIQ reads Argyll's own wording and "
     "picks the one that fits (see the third table)")),
    (tr("Patch read failed"), tr("Patch by patch"), tr("Strip read failed")),
    (tr("Strip read quickly"), tr("Strip reading"), tr("Slow down")),
    (tr("Wrong strip read"), tr("Strip reading"), tr("Strip read failed")),
    (tr("Unexpected Colour Response"), tr("Both"), tr("Patch reading looks off")),
    (tr("Strip may be misaligned"), tr("Strip reading"), tr("Strip read failed")),
    (tr("Strip read interrupted"), tr("Strip reading"), tr("Strip read failed")),
    # 4.3.131 (M-TOO-BRIGHT, awaiting approval): the calibration was probably
    # taken off the white tile, and the person has to act on the instrument
    (tr("These readings are too bright for paper"), tr("Both"),
     tr("Instrument error")),
    (tr("Patches still unread"), tr("Both"), tr("Strip read failed")),
    (tr("Averaging failed"), tr("Both"), tr("Strip read failed")),
    (tr("Some patches are still not read"), tr("Both"), tr("Instrument error")),
    (tr("Strip read twice"), tr("Strip reading"), tr("Instrument error")),
    (tr("Calibration required"), tr("Both"), tr("Instrument error")),
    # Knut approved this one (#182 5965735823): a calibration the user asked
    # for (K, or the Calibrate button) is not an error, so its window is
    # silent. Its failure window IS one, and takes the instrument sound.
    (tr("Calibrate the instrument (K or Calibrate)"), tr("Both"),
     tr("No sound")),
    (tr("The calibration did not succeed (K or Calibrate)"), tr("Both"),
     tr("Instrument error")),
    (tr("Confirm abort"), tr("Both"), tr("Instrument error")),
    (tr("Instrument disconnected"), tr("Both"), tr("Instrument error")),
    (tr("No instrument found"), tr("Both"), tr("Instrument error")),
    (tr("Instrument Not Available (in use by another program)"), tr("Both"),
     tr("Instrument error")),
    (tr("Instrument in Wrong Position"), tr("Both"), tr("Instrument error")),
    (tr("Instrument Not Accessible (claimed by a virtual machine)"), tr("Both"),
     tr("Instrument error")),
    (tr("Instrument Failed to Initialize"), tr("Both"), tr("Instrument error")),
    # 4.3.117 (M-CAL-START-FAILED, awaiting approval): the instrument opened,
    # its calibration at the start did not succeed
    (tr("The instrument could not be calibrated (at the start)"), tr("Both"),
     tr("Instrument error")),
    # 4.3.118 (M-INSTRUMENT-NO-ANSWER, awaiting approval): the instrument has
    # not opened 60 s after the start; Keep Waiting or Stop
    (tr("The instrument does not answer"), tr("Both"), tr("Instrument error")),
    (tr("Instrument Type Mismatch"), tr("Both"), tr("Instrument error")),
    (tr("Correction File Failed to Load"), tr("Both"), tr("Instrument error")),
    (tr("Instrument Mode Rejected"), tr("Both"), tr("Instrument error")),
    # 4.3.45 (M-FILTER-REFUSED, awaiting approval): the -F choice refused
    (tr("The instrument does not accept this filter choice"), tr("Both"),
     tr("Instrument error")),
    (tr("Instrument Error (anything else the instrument reports)"), tr("Both"),
     tr("Instrument error")),
    # The pause between pages (jctay 149802, Basti 2026-10-23; awaiting
    # confirmation): the strip just read has played Strip read OK, and the
    # pause is what the user asked for in Preferences, so it adds nothing.
    (tr("Pause after a page (Preferences option)"), tr("Strip reading"),
     tr("No sound")),
    (tr("All strips read / All patches read"), tr("Both"), tr("Measurement finished")),
]

#: Sounds that mark an event rather than a window.
EVENT_ROWS = [
    (tr("A patch was read and looks right"), tr("Patch by patch"), tr("Patch read OK")),
    (tr("A patch was read and looks off"), tr("Patch by patch"),
     tr("Patch reading looks off")),
    (tr("A strip was accepted"), tr("Strip reading"), tr("Strip read OK")),
    (tr("A strip was accepted but read quickly"), tr("Strip reading"), tr("Slow down")),
    # 4.3.52 (pharmacist, thread 17593; awaiting confirmation): the i1Pro 2
    # dual scan's first pass was not read; said at once, before pass 2.
    (tr("The first pass of a dual scan strip was not read (i1Pro 2)"),
     tr("Strip reading"), tr("Strip read failed")),
    # 2026-12-31 (awaiting confirmation): ...or it was read, but looks wrong.
    (tr("The first pass of a dual scan strip looks wrong (i1Pro 2)"),
     tr("Strip reading"), tr("Strip read failed")),
    # 4.3.140 (awaiting confirmation): ...and when it did read.
    (tr("The first pass of a dual scan strip was read (i1Pro 2)"),
     tr("Strip reading"), tr("First pass read (dual scan)")),
    (tr("The measurement finished"), tr("Both"), tr("Measurement finished")),
    (tr("A profile finished building"), tr("—"), tr("Profile build finished")),
]

#: Row 1 broken out: how a strip failure is classified, and the sound that
#: follows. Mirrors the wording tables in :mod:`core.measure_pace`.
FAILURE_ROWS = [
    (tr("Not enough samples per patch - Slow Down!"),
     tr("Too fast — ArgyllCMS says so itself"), tr("Slow down")),
    (tr("Reading is too short"),
     tr("Too fast — the whole swipe was over too quickly"), tr("Slow down")),
    (tr("Not enough patches"),
     # 4.3.129: with a measured speed that was fine it is not called too fast
     # (`paced_failure_kind`, 4.3.118); the table said "too fast" only
     tr("Often too fast, but not always: the movement may also have begun "
        "after the first patch or ended before the last, or two neighbouring "
        "patches look alike"),
     tr("Slow down; Strip read failed when the speed was fine")),
    (tr("Too many patches"),
     tr("Hesitant, not hurried — extra transitions were found, so telling you to "
     "slow down would be exactly the wrong advice"), tr("Strip read failed")),
    (tr("Swipe didn't start and end on the media"), tr("Positioning, not speed"),
     tr("Strip read failed")),
    (tr("Light level is too low / too high"),
     tr("The instrument or the sheet, not speed"), tr("Strip read failed")),
    (tr("Reading is inconsistent"),
     tr("Uneven rather than simply quick — blaming speed could send you the wrong "
     "way"), tr("Strip read failed")),
]


def _esc(text: str) -> str:
    """Escape a text for the HTML table.

    It still passes the text through `tr()`: the rows above are translated
    when this module is IMPORTED, and a translated text is its own miss, so a
    second `tr()` is a no-op on it and a rescue for an import that came before
    the language was set. Every literal below is written as ``tr("...")`` so
    that `scripts/i18n_extract.py` sees it as a key (B8-1418: written as
    ``_esc("...")`` it was a key in no catalogue, and the German app showed
    this help in English).
    """
    return html.escape(tr(text), quote=False)


def _table(headings, rows) -> str:
    out = ['<table border="1" cellspacing="0" cellpadding="6">',
           "<tr>" + "".join(f"<th>{_esc(h)}</th>" for h in headings) + "</tr>"]
    for n, row in enumerate(rows, start=1):
        cells = "".join(f"<td>{_esc(c)}</td>" for c in row)
        out.append(f"<tr><td>{n}</td>{cells}</tr>")
    out.append("</table>")
    return "\n".join(out)


def windows_and_sounds_html() -> str:
    """The tables as HTML, built from the rows above.

    :class:`ui.tooltip_button.TooltipButton` switches to rich text when a body
    contains a table.
    """
    return "\n\n".join([
        "<p>" + _esc(tr(
            "Every window a measurement can raise, and the sound played as it "
            "opens, not when you answer it. The names in the sound columns "
            "are the ones in Preferences → Sounds, so you can change any of "
            "them there.")) + "</p>",
        _table(("#", tr("Window"), tr("Reading mode"),
                tr("Sound played when it opens")),
               WINDOW_ROWS),
        "<p><b>" + _esc(tr("Sounds that are not windows.")) + "</b> "
        + _esc(tr("These mark an event as it happens.")) + "</p>",
        _table(("#", tr("Event"), tr("Reading mode"), tr("Sound")),
               EVENT_ROWS),
        "<p><b>" + _esc(tr("Row 1 in full.")) + "</b> " + _esc(tr(
            "A failed strip does not always mean the same thing, so ChromIQ "
            "reads ArgyllCMS's own wording and picks the sound that fits. Only "
            "a genuinely hurried scan is told to slow down: saying that to "
            "someone who hesitated, or whose instrument slid off the strip, "
            "would send them the wrong way.")) + "</p>",
        _table(("#", tr("What ArgyllCMS reports"), tr("What it means"),
                tr("Sound")),
               FAILURE_ROWS),
        "<p><b>" + _esc(tr("Two things worth knowing.")) + "</b> " + _esc(tr(
            "The completion sound waits half a second so the last strip's own "
            "cue can finish first (they used to arrive on top of each other). "
            "While stock ArgyllCMS chartread is doing the reading, ChromIQ "
            "plays no sounds for single patches and strips: chartread beeps "
            "for itself there and cannot be silenced, so you would hear "
            "everything twice. You still hear the sounds of ChromIQ's own "
            "windows, and the ones for a finished measurement and a finished "
            "profile. With "
            "ChromIQ's own reading engine you may also hear short beeps from "
            "ArgyllCMS: one when the instrument is ready for you to slide, and "
            "one or two after a reading. They do not belong to the sounds on "
            "this page and also come when “Play sounds during measurement” is "
            "off.")) + "</p>",
    ])
