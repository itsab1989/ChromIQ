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
    """The lower part: how the last reading went. *kind*: "ok", "close", "fast", or "" for nothing read yet."""
    kind: str = ""
    headline: str = ""
    detail: str = ""
    expected: tuple = ()
    measured: tuple = ()
    #: the strip that *detail* asks to read again
    again: str = ""

    def beside(self, want: "Want | None") -> "Last":
        """Another strip is asked for now (this one was skipped): only that it was not read, not to read it again."""
        if self.again and want is not None and want.kind == "strip" and want.name != self.again:
            return replace(self, detail="")
        return self

    def spoken(self) -> str:
        return ". ".join(x for x in (self.headline, self.detail) if x)


# ---- what starts a reading --------------------------------------------------------------------
def starts_it(family: "str | None", patch: bool, space: bool = True) -> str:
    """What the hand does, for an instrument *family* (`ui.ti2_loader.instrument_family`); "" where it is not known.

    Read in the drivers: a strip never starts from the keyboard ("don't trigger on user key if scan"). A patch starts
    with the instrument's button or the space bar; a CR30 takes the space bar only once its white tile is known
    (*space*). An unknown instrument gets no words: none are better than wrong ones."""
    if family == "spectroscan":
        return tr("Press Return") if patch else ""
    if family not in ("i1pro", "colormunki", "cr30"):
        return ""
    if not patch and family != "cr30":
        return tr("Hold the button and slide")
    return tr("Press the button on the instrument, or the space bar") if patch and space else tr(
        "Press the button on the instrument")


def ready_for_patch(patch: str, start: str) -> str:
    """The status line patch by patch, with every key that takes the reading (`starts_it` names the usual two). Where
    the space bar does, Return does too: ArgyllCMS's reader and the CR30 take either."""
    if start == tr("Press the button on the instrument, or the space bar"):
        start = tr("Press the button on the instrument, the space bar or Return")
    ready = tr("Ready to read patch {patch}.").format(patch=patch)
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
            lines = [tr("pass 2 of 2") if w.passes == 2 else tr("pass 1 of 2"),
                     " · ".join(x for x in (tr("UV light") if w.passes == 2 else tr("lamp"), start) if x)]
        elif start:
            lines = [start]
        return Now(PERSON, tr("Read again: strip") if w.again else tr("Read strip"), w.name,
                   [*lines, page][:2] if page else lines, w.passes)
    if w.kind == "patch":
        lines = [tr("expected")] if w.colour else []
        return Now(PERSON, tr("Read again: patch") if w.again else tr("Read patch"), w.name,
                   [x for x in (*lines, start, page) if x][:2], colour=tuple(w.colour))
    if w.kind == "row":
        return Now(MACHINE, tr("The i1iSis is reading row") if w.who == "isis" else tr("The table is reading row"),
                   w.name, [x for x in (tr("patch {patch}").format(patch=w.at) if w.at else "", page) if x])
    if w.kind in ("told", "calibrating"):
        return Now(PERSON, title=w.name, lines=[w.how] if w.how else [])
    if w.kind == "all_read":
        return Now(NOBODY, title=tr("Everything is read"),
                   lines=[*([tr("To read a strip again, click it in the chart.")] if w.how == "strips" else []),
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
    return Now(PERSON, title=text, lines=[tr("To go on, press the button on the instrument once, or press Return")])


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


def pass_one_refused(strip: str, red: bool = False) -> Want:
    """The first pass did not read, and the instrument waits for one press (M-DUAL-PASS-ONE-REFUSED has it all).
    *red*: it flashes red twice first, and the press comes after that (M-DUAL-PASS-ONE-REFUSED-RED)."""
    return Want("told", tr("Strip {strip}: pass 1 was not read").format(strip=strip),
                how=tr("Wait for the two red flashes, then press the button once") if red else
                tr("Press the button on the instrument once, then read pass 1 again"))


def pass_one_doubt(strip: str, kind: str = "", like: str = "") -> Want:
    """The first pass is not what was asked for: why (`MeasureManager._pass_one_doubt`'s *kind*, *like* the strip it
    looks like), and the two ways on (M-DUAL-PASS-ONE-DOUBT has it all)."""
    why = {"other": tr("Strip {strip}: pass 1 looks like strip {like}"),
           "twice": tr("Strip {strip}: pass 1 looks like strip {like} read again"),
           "reversed": tr("Strip {strip}: pass 1 looks back to front")}.get(
               kind, tr("Strip {strip}: pass 1 looks shifted"))
    return Want("told", why.format(strip=strip, like=like),
                how=tr("Do not slide the instrument: press its button once, then read pass 1 again. "
                       "Sure the strip is right? Then read pass 2."))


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
                      "colormunki": tr("Leave the dial on the calibration position")}.get(
                          family or "", tr("Leave the instrument where it is"))
    return Want("calibrating", title, how=how or tr("ChromIQ tells you when the calibration is done."))


def not_calibrated() -> Want:
    """A calibration asked for during the measurement failed: nothing is read until one succeeds."""
    return Want("told", tr("The instrument is not calibrated"),
                how=tr("Press K or Calibrate to try again, or Stop to end."))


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
        "close": ("close", tr("Strip {strip}: close to the limit")),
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


def row_read(row: str, ok: bool) -> Last:
    return Last("ok" if ok else "close", (tr("Row {row}: read") if ok else tr("Row {row}: could not be read")).format(
        row=row))


def nothing_yet(kind: str, continued: "tuple[int, int] | None" = None, reading: int = 1) -> Last:
    """Before the first reading: what a continued measurement starts from, or which reading of the chart this is."""
    if continued and continued[0]:
        return Last("", tr("Continued: {done} of {total} patches are read already").format(
            done=continued[0], total=continued[1]))
    first = {"strip": tr("No strip read yet"), "patch": tr("No patch read yet"), "row": tr("No row read yet")}.get(kind, "")
    if reading > 1:
        return Last("", " · ".join(x for x in (tr("Reading {n} of this chart").format(n=reading), first) if x))
    return Last("", first)
