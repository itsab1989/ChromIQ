"""What a measurement wants now, and how the last reading went: one set of words for every instrument.

The Measure tab says it with two calls, and `ui/reading_card.py` shows it:

    self._say_now(Want("strip", name="F", page=1, pages=2))
    self._say_last(strip_read("E", "ok"))

No Qt and no tab in here. An instrument that says nothing is "Measuring", with the patches read so far: a neutral line is
true of every instrument, and an old strip's name is not. Guide: `docs/adding_an_instrument.md`, section 12b.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

from core.i18n import tr

PERSON, MACHINE, NOBODY = "person", "machine", "nobody"


@dataclass(frozen=True)
class Want:
    """What the measurement waits for, as a route of the tab knows it.

    *kind*: "strip" and "patch" are read by the person, "row" by the instrument itself; "measuring" names nothing;
    "ready" is the time before the first and between two readings; "all_read": nothing is left; "told": *name* is a
    whole sentence and *how* the one below it; "calibrating" is the same while the instrument calibrates."""
    kind: str = "ready"
    name: str = ""              # the strip, the patch, the row
    page: int = 0               # 1-based; 0 is not known
    pages: int = 1
    passes: int = 0             # 0: no dual scan, else the pass wanted (1 or 2)
    again: bool = False         # it has a reading already
    at: str = ""                # the patch of the row that is read now
    colour: tuple = ()          # the expected colour of the patch, RGB
    who: str = ""               # a row: "table" or "isis"
    how: str = ""
    larger: str = ""            # see `Now.larger`


@dataclass
class Now:
    """What stands in the upper part of the box."""
    actor: str = NOBODY         # whose turn it is; only a person's turn has the coloured edge
    kicker: str = ""            # the small words above the letter
    label: str = ""             # "F", "A15"
    lines: list = field(default_factory=list)    # beside the letter; the first is the larger one
    passes: int = 0
    colour: tuple = ()
    title: str = ""             # in place of the letter: a pause, an open window
    brief: str = ""             # the first line in fewer words, where the box has only one line
    larger: str = ""            # one more sentence in the larger box, which hides the log, where there is room

    def in_one_line(self) -> str:
        """What is wanted and its name, as "Read strip: F": side by side without the colon the words of some
        languages stand in the wrong order ("Streifen messen E")."""
        if not (self.kicker and self.label):
            return self.kicker or self.label
        if ":" in self.kicker or "\uff1a" in self.kicker:      # "Read again: strip"
            return f"{self.kicker} {self.label}"
        return tr("{what}: {name}").format(what=self.kicker, name=self.label)

    def spoken(self) -> str:
        """The whole of it for a screen reader."""
        head = self.in_one_line() or self.title
        return ". ".join(x for x in [head, *self.lines] if x)


@dataclass
class Last:
    """The lower part: how the last reading went. *kind*: "ok", "close", "fast", or "" for nothing read yet; "held"
    stands there for a moment in its place: why a click or a key did nothing (`held_back`)."""
    kind: str = ""
    headline: str = ""
    detail: str = ""
    expected: tuple = ()
    measured: tuple = ()
    #: the strip that *detail* asks to read again
    again: str = ""
    #: the whole of it in one line, where the box has only one ("held")
    short: str = ""

    def beside(self, want: "Want | None") -> "Last":
        """Another strip is asked for now (this one was skipped): only that it was not read, not to read it again."""
        if self.again and want is not None and want.kind == "strip" and want.name != self.again:
            return replace(self, detail="")
        return self

    def spoken(self) -> str:
        return ". ".join(x for x in (self.headline, self.detail) if x)


# ---- what starts a reading --------------------------------------------------------------------
def starts_it(family: "str | None", patch: bool, space: bool = True, dial_back: bool = False,
              two_readings: bool = False) -> str:
    """What the hand does, for an instrument *family* (`ui.ti2_loader.instrument_family`); "" where it is not known.

    Every way that works is named, and none that does not (the owner, 2027-01-01). Read in the drivers: a strip never
    starts from the keyboard ("don't trigger on user key if scan"). A patch starts with the instrument's button, the
    space bar or Return; a CR30 takes the keys only once its white tile is known (*space*). An unknown instrument gets no words: none are better than wrong ones.

    The beep: `issue_scan_ready` in the drivers of the i1Pro family and of the ColorMunki, for every strip, the second
    pass of a dual scan as well. Who slides at once loses the first patches. *dial_back*: a ColorMunki was just
    calibrated, which it only does with its dial on the calibration position: two steps, one on each line. *two_readings*: a dual scan patch by
    patch reads the patch twice for one press. A SpectroScan patch by patch never moves its head by itself."""
    if family == "spectroscan":
        return tr("Move the measuring head over the patch, then press the space bar or Return") if patch else ""
    if family not in ("i1pro", "colormunki", "cr30"):
        return ""
    if family == "colormunki" and dial_back:
        return tr("First turn the dial back to the measuring position") + "\n" + (
            tr("Then press the button, the space bar or Return") if patch else
            tr("Then hold the button, wait for the beep and slide"))
    if patch and two_readings:
        return tr("Press the button, the space bar or Return, and keep still until both readings are done")
    if not patch and family != "cr30":
        return tr("Hold the button, wait for the beep, then slide along the strip")
    return tr("Press the button on the instrument, the space bar or Return") if patch and space else tr(
        "Press the button on the instrument")


def in_short(start: str) -> str:
    """`starts_it` in fewer words, for the box in one line; "" where there are none."""
    if "\n" in start:                       # a ColorMunki after its calibration
        return tr("Turn the dial back first")
    return tr("Hold the button and slide along the strip") if start and start == tr(
        "Hold the button, wait for the beep, then slide along the strip") else ""


def ready_for_patch(patch: str, start: str) -> str:
    """The status line patch by patch, with every key that takes the reading, as the box says it."""
    ready = tr("Ready to read patch {patch}.").format(patch=patch)
    if "\n" in start:
        return sentences(ready, *start.split("\n"), " ").rstrip()
    return f"{ready} {start}." if start else ready


def sentences(*parts: str) -> str:
    """Several translated texts as sentences behind each other. A text that has its own full stop keeps it, and one in
    Japanese or Chinese gets the full stop of its script, without a space."""
    out = ""
    for part in (x for x in parts if x):
        if out:
            wide = ord(out[-1]) > 0x2E7F
            if out[-1] not in ".!?:。！？：":
                out += "。" if wide else "."
            out += "" if ord(out[-1]) > 0x2E7F else " "
        out += part
    return out


# ---- what is wanted now -----------------------------------------------------------------------
def say_want(w: Want, start: str = "", progress: "tuple[int, int] | None" = None) -> Now:
    """*w* in words. *start*: `starts_it`. *progress*: (patches read, patches of the chart)."""
    page = tr("page {page} of {pages}").format(page=w.page, pages=w.pages) if w.page and w.pages > 1 else ""
    if w.kind == "strip":
        lines = []
        if w.passes:
            # (pass 2 starts like pass 1; what is new is that the ruler loses its place when the instrument is lifted)
            lines = [tr("pass 2 of 2"), " · ".join((tr("UV light"), tr(
                "Do not lift the instrument. Read the strip once more")))] if w.passes == 2 else [
                    tr("pass 1 of 2"), " · ".join(x for x in (tr("lamp"), start) if x)]
        elif start:
            lines = start.split("\n")       # (two steps leave no room for the page)
        return Now(PERSON, tr("Read again: strip") if w.again else tr("Read strip"), w.name,
                   [*lines, page][:2] if page else lines, w.passes, brief="" if w.passes else in_short(start))
    if w.kind == "patch":
        steps = start.split("\n")
        # (two steps need the room of the expected colour, which the preview shows as well)
        colour = () if len(steps) > 1 else tuple(w.colour)
        return Now(PERSON, tr("Read again: patch") if w.again else tr("Read patch"), w.name,
                   [x for x in (tr("expected") if colour else "", *steps, page) if x][:2], colour=colour, brief=in_short(start))
    if w.kind == "row":
        return Now(MACHINE, tr("The i1iSis is reading row") if w.who == "isis" else tr("The table is reading row"),
                   w.name, [x for x in (tr("patch {patch}").format(patch=w.at) if w.at else "", page) if x])
    if w.kind in ("told", "calibrating"):
        return Now(PERSON, title=w.name, lines=[w.how] if w.how else [], larger=w.larger)
    if w.kind == "all_read":
        return Now(NOBODY, title=tr("Everything has been read"),
                   lines=[*({"strips": [tr("To read a strip again, click it in the chart.")],
                             "patches": [tr("To read a patch again, click it in the chart.")]}.get(w.how, [])),
                          tr("To finish, press “{stop}”.").format(stop=tr("Stop"))])
    if w.kind == "measuring":
        return Now(MACHINE, title=tr("Measuring"), lines=[read_so_far(*progress)] if progress and progress[1] else [])
    return Now(NOBODY, title=tr("Getting ready"), lines=[])


def settings_words(guided: bool, conditions: str = "", patch: bool = False, both: bool = False,
                   wrong_strip: bool = False) -> str:
    """The settings of the running measurement in one line; only what is known and what steers it is named."""
    said = [conditions, tr("patch by patch") if patch else "", tr("both directions") if both and not patch else "",
            tr("wrong strip check on") if wrong_strip and not patch else ""]
    return " · ".join([tr("Guided") if guided else tr("Manual"), *([x for x in said if x] or [tr("settings of this measurement")])])


def read_so_far(done: int, total: int) -> str:
    return tr("{done} of {total} patches read").format(done=done, total=total)


def window_open(title: str, answer: bool = True) -> Now:
    """A window is open: its own title, so that no list of windows is kept here. *answer*: it waits for the person."""
    if not answer:
        return Now(MACHINE, title=title)
    return Now(PERSON, title=title or tr("Paused"), lines=[tr("The window is waiting for you")])


def paused_by_button(where: str, label: str) -> Now:
    """The pause a double or triple press on the instrument made: nothing is read while it lasts."""
    text = tr("Paused at patch {patch}").format(patch=label) if where == "patch" else tr(
        "Paused at strip {strip}").format(strip=label)
    return Now(PERSON, title=text, lines=[tr("To go on, press the button on the instrument once, the space bar or Return")])


@dataclass(frozen=True)
class PagePause:
    """The pause between two pages, in the words the box shows (`TabMeasure._page_pause_texts` makes them)."""
    title: str = ""             # "Page 1 of 3 is done"
    text: str = ""              # what to do
    click: str = ""             # how to read any strip again
    head: str = ""              # "Page 1, worth a second look:", or that nothing is marked
    marks: tuple = ()           # "B (2 patches)": short, for one line
    full: tuple = ()            # the same with the patches' names, one line each (the log has them too)
    more: str = "{n}"           # "and {n} more"
    reread: str = ""
    reread_tip: str = ""
    go_on: str = ""
    short: str = ""             # `click` where there is no room for all of it


def page_pause(pause: PagePause) -> Now:
    """The same for a screen reader, and for the box in one line."""
    return Now(PERSON, title=pause.title, lines=[pause.text, " ".join([pause.head, *pause.full])])


def pass_one_refused(strip: str, red: bool = False, refusal: "dict | None" = None) -> Want:
    """The first pass did not read, and the instrument waits for one press (M-DUAL-PASS-ONE-REFUSED has it all).
    *red*: it flashes red twice first, and the press comes after that (M-DUAL-PASS-ONE-REFUSED-RED). *refusal*: what
    the ruler shows about it (`strip_reasons.refusal`): then the title says why, and the step below how to do it."""
    kind = (refusal or {}).get("kind")
    why = {"sheet": tr("Strip {strip}: about {seen} patches seen, not {expected}. Is this the right sheet?"),
           "ends": tr("Strip {strip}: pass 1 began or ended on a patch"),
           "uneven": tr("Strip {strip}: all {expected} patches seen, but not clearly separated")}.get(
               kind, tr("Strip {strip}: pass 1 was not read"))
    how = {"ends": tr("Press the button on the instrument once. Then read pass 1 again: start and stop on the white paper"),
           "uneven": tr("Press the button on the instrument once. Then read pass 1 again: slide evenly from start to end")}.get(
               kind, tr("Press the button on the instrument once, then read pass 1 again"))
    return Want("told", why.format(strip=strip, seen=(refusal or {}).get("seen"), expected=(refusal or {}).get("expected")),
                how=tr("Wait for the two red flashes, then press the button once") if red else how,
                larger=tr("To skip this strip: press the button once, without sliding, then click the strip you want "
                          "on the screen."))


def pass_one_doubt(strip: str, kind: str = "", like: str = "", again: bool = False) -> Want:
    """The first pass is not what was asked for: why (`MeasureManager._pass_one_doubt`'s *kind*, *like* the strip it
    looks like), and what to do. *again*: the same strip was doubted just before. Only then is the other way on named,
    to read pass 2: someone who has just moved to the right strip read "sure the strip is right?" as "yes, now it is",
    and slid (2027-01-01). M-DUAL-PASS-ONE-DOUBT has it all."""
    why = {"other": tr("Strip {strip}: pass 1 looks like strip {like}"),
           "twice": tr("Strip {strip}: was that strip {like} again?"),
           "reversed": tr("Strip {strip}: pass 1 looks back to front"),
           "skipped": tr("Strip {strip}: pass 1 probably skipped a patch")}.get(
               kind, tr("Strip {strip}: patches look shifted in pass 1"))
    return Want("told", why.format(strip=strip, like=like),
                how=tr("Sure that pass 1 was right? Then read pass 2 now. If not, press the button on the "
                       "instrument once, without sliding, and read pass 1 again.") if again else
                tr("Press the button on the instrument once, without sliding: this clears pass 1. "
                   "Then read pass 1 of strip {strip} again.").format(strip=strip),
                larger="" if again else tr("Other options are in the log."))


def held_back(strip: str, press: bool) -> "Last":
    """A click or a key asked for another strip while this one is not finished (M-DUAL-PRESS-FIRST, M-DUAL-PASS-HELD).
    *press*: one press is due, not a second pass. The question comes first: the owner read "ChromIQ stays on strip C" and
    a step below it as an order to everybody, and it is only for who wants another strip (2027-01-01)."""
    if press:
        return Last("held", tr("Change strip? Press the button first"),
                    tr("Press the button on the instrument once, without sliding. Then click the strip you want on the screen."),
                    short=tr("Change strip? Press the button once, then click the strip"))
    title = tr("Change strip? Read pass 2 first")
    return Last("held", title, tr("Read pass 2 of strip {strip}. Then click the strip you want on the screen.").format(
        strip=strip), short=title)


def calibration_waits(strip: str, press: bool) -> "Last":
    """A calibration asked for while this strip is not finished: it is kept, and starts after the step named here.
    *press*: as in `held_back`."""
    if press:
        title = tr("Calibration: press the button first")
        return Last("held", title, tr("Press the button on the instrument once, without sliding. The calibration starts "
                                      "after that."), short=title)
    title = tr("Calibration: read pass 2 first")
    return Last("held", title, tr("Read pass 2 of strip {strip}. The calibration starts after that.").format(
        strip=strip), short=title)


def sheet_wanted(title: str) -> Want:
    """The instrument waits for a sheet (FD-9). *title*: what its note beside it is called."""
    return Want("told", title, how=tr("Follow the note on the screen."))


def paused_unsaved(button: str, stop: str) -> Want:
    """The measurement stopped by itself and its readings are not saved yet (FD-9): nothing runs, two ways on."""
    return Want("told", tr("Paused"), how=tr("To go on, press “{button}”. To save or end, press “{stop}”.").format(
        button=button, stop=stop))


def calibrating(family: "str | None", title: str = "", how: str = "") -> Want:
    """The calibration runs, and the person must leave the instrument alone until it is done. *title*, *how*: a scan
    with words of its own for it (the dual scan reads the tile a second time)."""
    title = title or {"i1pro": tr("Keep the instrument on its white tile"),
                      "colormunki": tr("Leave the dial in the calibration position")}.get(
                          family or "", tr("Leave the instrument where it is"))
    return Want("calibrating", title, how=how or tr("ChromIQ tells you when the calibration is done."))


def not_calibrated(button: bool = True) -> Want:
    """A calibration asked for during the measurement failed: nothing is read until one succeeds. *button*: the
    Calibrate button is there; Preferences shows it only on request, and K works without it."""
    return Want("told", tr("The instrument is not calibrated"),
                how=tr("Press K or Calibrate to try again, or Stop to end.") if button else
                tr("Press K to try again, or Stop to end."))


def calibrate_first(title: str, button: bool = True) -> Want:
    """A dual scan whose calibration cannot give M1 and M2: *title* says what is lost without a new one."""
    return Want("told", title, how=tr("Press K or Calibrate") if button else tr("Press K"))


def gave_up(patch: str) -> Want:
    """A CR30 refused this patch again and again, and ChromIQ stopped listening (M-CR30-PATCH-GAVE-UP has it all). A
    click on a patch, this one too, starts it again (`MeasureBridge.on_patch_ready`), and that is the simplest way."""
    return Want("told", tr("Patch {patch} could not be read").format(patch=patch),
                how=tr("Check that the magnetic cap is off. Then click the patch in the chart to try again, or press "
                       "“{stop}”.").format(stop=tr("Stop")))


def line_up(patch: str) -> Want:
    """A SpectroScan asks where its sheet lies: the sight goes over three patches, one after the other."""
    return Want("told", tr("Line up the sheet: patch {patch}").format(patch=patch),
                how=tr("Move the sight over this patch with the table's own controls, then press the space bar or Return"))


def press_to_end(strip: str) -> Want:
    return Want("told", tr("Strip {strip} is not finished yet").format(strip=strip),
                how=tr("Press the button on the instrument once"))


# ---- how the last reading went ----------------------------------------------------------------
def strip_read(strip: str, verdict: str, detail: str = "") -> Last:
    """*verdict*: "read" (its speed is not judged), "ok", "close", "fast", or why it failed: "failed", "failed_fast",
    "failed_slow", "failed_unclear" (`core.measure_pace.failed_strip_case`)."""
    kind, text = {
        "read": ("ok", tr("Strip {strip}: read")),
        "ok": ("ok", tr("Strip {strip}: good reading speed")),
        "close": ("close", tr("Strip {strip}: almost too fast")),
        "fast": ("fast", tr("Strip {strip}: too fast, read more slowly")),
        "failed": ("close", tr("Strip {strip} was not read")),
        "failed_fast": ("fast", tr("Strip {strip} was not read")),
        "failed_slow": ("close", tr("Strip {strip} was not read")),
        "failed_unclear": ("close", tr("Strip {strip} was not read")),
    }[verdict]
    why = {"failed": tr("The speed was probably not the problem. Please read the strip again."),
           "failed_fast": tr("Probably too fast. Please read it again, more slowly."),
           "failed_slow": tr("The movement was probably uneven. Please read it again at a steady speed."),
           "failed_unclear": tr("Please read the strip again.")}.get(verdict, "")
    return Last(kind, text.format(strip=strip), " · ".join(x for x in (why, detail) if x), again=strip if why else "")


def patch_read(patch: str, suspicious: bool, expected: tuple = (), measured: tuple = ()) -> Last:
    text = tr("Patch {patch}: far from expected") if suspicious else tr("Patch {patch}: read")
    return Last("close" if suspicious else "ok", text.format(patch=patch),
                " · ".join(x for x in (tr("Worth reading again") if suspicious else "",
                                       tr("expected / measured") if expected else "") if x), tuple(expected), tuple(measured))


def patch_failed(patch: str) -> Last:
    return Last("close", tr("Patch {patch} was not read").format(patch=patch), tr("Please read the patch again."))


def row_dropped(row: str) -> Last:
    """The table read the row, and the check of its place did not let its readings stand."""
    return Last("close", tr("Row {row}: readings not kept").format(row=row), tr("This row counts as not read."))


def row_read(row: str, ok: bool) -> Last:
    return Last("ok" if ok else "close", (tr("Row {row}: read") if ok else tr("Row {row}: could not be read")).format(
        row=row))


def nothing_yet(kind: str, continued: "tuple[int, int] | None" = None, reading: int = 1) -> Last:
    """Before the first reading: what a continued measurement starts from, or which reading of the chart this is."""
    if continued and continued[0]:
        return Last("", tr("Continued: {done} of {total} patches have already been read").format(
            done=continued[0], total=continued[1]))
    first = {"strip": tr("No strip read yet"), "patch": tr("No patch read yet"), "row": tr("No row read yet")}.get(kind, "")
    if reading > 1:
        return Last("", " · ".join(x for x in (tr("Reading {n} of this chart").format(n=reading), first) if x))
    return Last("", first)
