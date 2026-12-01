# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""ONLY THESE STRIPS (i1iO table, Beta, wish A of 2026-11-29): the line a person types, read.

"A-G,K,Z", "A-G+K", "a - g, k" ... name whole strips of the loaded chart. This module turns such
a line into the set of strips (and their patch locations) or into a refusal with its reason, and
nothing else: no Qt, no files, no table. It is read BEFORE anything is written at START
(DESIGN.md v2 §1.1, §7).

THE STRIP OF A PATCH comes from the caller's own ``strip_of`` (the Measure tab passes its
``_strip_of``, the code its refine list uses, ``ChartLabels.split`` underneath), so the field and
the refine list can never disagree about which strip a patch is in. Strip ORDER is the chart's
label index (``ChartLabels.strip_index``): AA comes after Z, custom patterns and numbered strips
work.

HOW A LINE IS READ (§7):

1. normalise: full-width forms (U+FF01 to U+FF5E) to ASCII, every dash to "-", the ideographic
   comma and space to "," and " ";
2. join ranges: spaces around a dash go ("A - G" is "A-G");
3. split items on "," "+" ";" and spaces; empty items are ignored;
4. resolve each item: one strip, or "X-Y" by label index. Case does not matter, unless two strips
   of the chart differ only by case: a word that matches both but neither exactly is refused as
   unclear (a word that matches one of them exactly names that one).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from core.i18n import tr

#: every dash a keyboard or an input method may give, read as "-"
DASHES = "‐‑‒–—―−﹘﹣－"
#: the item separators after normalising (the ideographic comma becomes ",")
_SEPARATORS = ",+;"
_SPLIT_RE = re.compile(r"[,+;\s]+")
_JOIN_RE = re.compile(r"\s*-\s*")

#: refusal codes (tests and the app log name them; the words are :attr:`StripChoiceError.text`)
EMPTY = "empty"
UNKNOWN = "unknown_strip"
BACKWARDS = "backwards"
OPEN_RANGE = "open_range"
CHAINED = "chained_range"
PATCH = "patch_location"
NUMBER = "number_on_lettered_chart"
CHARACTERS = "other_characters"
UNCLEAR = "unclear_case"
NO_CHART = "no_chart"


class StripChoiceError(ValueError):
    """The line names no strips this chart can read; :attr:`text` says why, in the shown
    language."""

    def __init__(self, code: str, text: str, **detail) -> None:
        super().__init__(text)
        self.code = code
        self.text = text
        self.detail = detail


@dataclass(frozen=True)
class StripChoice:
    """The strips a line names (labels, in the chart's order), their patch locations, and the
    pages (1-based) they lie on (empty when the caller gave no pages)."""

    strips: "tuple[str, ...]"
    locs: "frozenset[str]"
    pages: "tuple[int, ...]" = ()
    #: the chart's strip count (for "9 of 46 strips")
    chart_strips: int = 0
    #: the chart's strips in order (for the ranges of :meth:`text`)
    order: "tuple[str, ...]" = field(default=(), repr=False)

    def text(self) -> str:
        """The choice written back, runs of the chart's neighbouring strips as ranges:
        "A-G, K, Z"."""
        return compress(self.strips, self.order)

    def summary(self) -> str:
        """The valid field's tooltip: "A-G, K, Z: 9 strips, 216 patches, pages 1 and 2"."""
        return tr("{strips}: {counts}").format(strips=self.text(), counts=self.counts())

    def counts(self) -> str:
        """"9 strips, 216 patches, pages 1 and 2"."""
        n = len(self.strips)
        strips = (tr("1 strip") if n == 1 else tr("{n} strips").format(n=n))
        return f"{strips}, {self.rest()}"

    def rest(self) -> str:
        """"216 patches, pages 1 and 2" (the pages only when known)."""
        k = len(self.locs)
        out = tr("1 patch") if k == 1 else tr("{n} patches").format(n=k)
        if self.pages:
            out += ", " + pages_text(self.pages)
        return out


def pages_text(pages) -> str:
    """"page 2", "pages 1 and 2", "pages 1, 2 and 4"."""
    pages = sorted(set(int(p) for p in pages))
    if len(pages) == 1:
        return tr("page {page}").format(page=pages[0])
    head = ", ".join(str(p) for p in pages[:-1])
    return tr("pages {pages} and {last}").format(pages=head, last=pages[-1])


def compress(strips, order) -> str:
    """*strips* as ranges of neighbours in *order* ("A-G, K, Z"); a run of two stays "A, B"
    would read oddly as "A-B", so two neighbours are written as a range too ("A-B")."""
    pos = {s: i for i, s in enumerate(order)}
    known = sorted((s for s in strips if s in pos), key=lambda s: pos[s])
    out: "list[list[str]]" = []
    for s in known:
        if out and pos[s] == pos[out[-1][-1]] + 1:
            out[-1].append(s)
        else:
            out.append([s])
    parts = [r[0] if len(r) == 1 else f"{r[0]}-{r[-1]}" for r in out]
    parts += [s for s in strips if s not in pos]
    return ", ".join(parts)


def normalise(text: str) -> str:
    """Steps 1 and 2 of §7: full-width forms and every dash to ASCII, spaces around a dash
    removed. Case is left as typed (it is decided per word, against the chart's labels)."""
    out = []
    for ch in str(text or ""):
        c = ord(ch)
        if ch in DASHES:
            out.append("-")
        elif 0xFF01 <= c <= 0xFF5E:
            out.append(chr(c - 0xFEE0))
        elif ch == "、":          # the ideographic comma
            out.append(",")
        elif ch == "　":          # the ideographic space
            out.append(" ")
        else:
            out.append(ch)
    return _JOIN_RE.sub("-", "".join(out)).strip()


def items(text: str) -> "list[str]":
    """Step 3: the items of a normalised line, empty ones left out."""
    return [t for t in _SPLIT_RE.split(text) if t]


class _Chart:
    """The chart as the reader of a line needs it: its strips in order, their patches, their
    pages, and how a word is matched to a strip label."""

    def __init__(self, labels, locations, strip_of, page_of=None) -> None:
        self.labels = labels
        self.strip_locs: "dict[str, list[str]]" = {}
        for loc in locations or ():
            s = str(strip_of(loc) or "")
            if s:
                self.strip_locs.setdefault(s, []).append(str(loc))

        def key(s: str):
            i = labels.strip_index(s) if labels is not None else -1
            return (0, i, s) if i >= 0 else (1, 0, s)
        self.order: "list[str]" = sorted(self.strip_locs, key=key)
        self.pos = {s: i for i, s in enumerate(self.order)}
        self.by_upper: "dict[str, list[str]]" = {}
        for s in self.order:
            self.by_upper.setdefault(s.upper(), []).append(s)
        self.loc_upper = {str(l).upper(): str(l) for l in (locations or ())}
        self.page_of = dict(page_of or {})
        self.numbered = any(s.isdigit() for s in self.order)
        self.label_chars = {ch for s in self.order for ch in s}

    def strip(self, word: str) -> "str | None":
        """The strip label *word* names, None for none; raises UNCLEAR for a word that two
        labels match by case only and neither exactly."""
        if word in self.pos:
            return word
        found = self.by_upper.get(word.upper(), [])
        if len(found) == 1:
            return found[0]
        if len(found) > 1:
            raise StripChoiceError(UNCLEAR, tr(
                "{word} could name more than one strip of this chart: {strips}. Write it as it "
                "is printed beside the strip.").format(word=word, strips=", ".join(found)),
                word=word)
        return None

    def strips_text(self) -> str:
        """"Its strips are A to BD (pages 1 to 3)."""
        if not self.order:
            return ""
        first, last = self.order[0], self.order[-1]
        pages = sorted({p for s in self.order for p in self.pages_of(s)})
        if not pages:
            return tr("Its strips are {first} to {last}.").format(first=first, last=last)
        if len(pages) == 1:
            where = tr("page {page}").format(page=pages[0])
        else:
            where = tr("pages {first} to {last}").format(first=pages[0], last=pages[-1])
        return tr("Its strips are {first} to {last} ({pages}).").format(
            first=first, last=last, pages=where)

    def pages_of(self, strip: str) -> "set[int]":
        return {self.page_of[l] for l in self.strip_locs.get(strip, ()) if l in self.page_of}

    def unknown(self, word: str) -> StripChoiceError:
        """The refusal of a word that is not a strip: a patch location, a number on a lettered
        chart, or an unknown strip."""
        loc = self.loc_upper.get(word.upper())
        if loc is not None:
            strip = None
            try:
                sp = self.labels.split(loc) if self.labels is not None else None
                strip = self.labels.strip(sp[0]) if sp is not None else None
            except Exception:      # noqa: BLE001 - the words only
                strip = None
            strip = strip or next((s for s, ls in self.strip_locs.items() if loc in ls), "")
            return StripChoiceError(PATCH, tr(
                "{word} is a patch. Name its strip instead: {strip}. Only whole strips can be "
                "read.").format(word=word, strip=strip), word=word, strip=strip)
        if word.isdigit() and not self.numbered:
            return StripChoiceError(NUMBER, tr(
                "Patches cannot be chosen by number. Name strips by their letters."), word=word)
        return StripChoiceError(UNKNOWN, (tr("This chart has no strip {word}.").format(
            word=word) + " " + self.strips_text()).strip(), word=word)


def parse(text: str, labels, locations, strip_of, page_of=None) -> StripChoice:
    """The strips the line *text* names on the chart whose patch *locations* (its SAMPLE_LOCs)
    and *labels* (its ``ChartLabels``) are given; *strip_of* is the caller's own location ->
    strip label rule (the tab's ``_strip_of``); *page_of* optionally maps a location to its page
    (1-based) for the words and the summary. Raises :class:`StripChoiceError` with the reason."""
    chart = _Chart(labels, locations, strip_of, page_of)
    if not chart.order:
        raise StripChoiceError(NO_CHART, tr(
            "The chart has no strips that could be read."))
    line = normalise(text)
    allowed = set(_SEPARATORS) | {"-"} | chart.label_chars
    for ch in line:
        if not (ch.isalnum() or ch.isspace() or ch in allowed):
            raise StripChoiceError(CHARACTERS, tr(
                "Only whole strips can be chosen. Use letters, commas, + and -."), char=ch)
    words = items(line)
    if not words:
        raise StripChoiceError(EMPTY, tr("Name the strips to measure, for example A-G, K, Z."))
    chosen: "set[str]" = set()
    for word in words:
        if "-" in word:
            parts = word.split("-")
            if len(parts) > 2:
                raise StripChoiceError(CHAINED, tr(
                    "Write one range at a time, for example A-C, C-E."), word=word)
            a, b = parts
            if not a or not b:
                raise StripChoiceError(OPEN_RANGE, tr(
                    "A range needs a first and a last strip, for example A-G."), word=word)
            first = chart.strip(a)
            if first is None:
                raise chart.unknown(a)
            last = chart.strip(b)
            if last is None:
                raise chart.unknown(b)
            i, j = chart.pos[first], chart.pos[last]
            if i > j:
                raise StripChoiceError(BACKWARDS, tr(
                    "{word} runs backwards. Did you mean {fixed}?").format(
                    word=f"{a}-{b}", fixed=f"{last}-{first}"), word=word)
            chosen.update(chart.order[i:j + 1])
        else:
            s = chart.strip(word)
            if s is None:
                raise chart.unknown(word)
            chosen.add(s)
    strips = tuple(sorted(chosen, key=lambda s: chart.pos[s]))
    locs = frozenset(l for s in strips for l in chart.strip_locs[s])
    pages = tuple(sorted({p for s in strips for p in chart.pages_of(s)}))
    return StripChoice(strips, locs, pages, len(chart.order), tuple(chart.order))


def page_of_sheet(sheet) -> "dict[str, int]":
    """{location: page (1-based)} of a table sheet (``drivable_sheet``)."""
    out: "dict[str, int]" = {}
    for pg, page in enumerate((sheet or {}).get("pages", []) or []):
        for st in page.get("strips", []) or []:
            for q in st.get("patches", []) or []:
                if q.get("loc") is not None:
                    out[str(q["loc"])] = pg + 1
    return out


def lone_strips(locs, sheet, strip_of) -> "list[str]":
    """The strips of a choice (*locs*: its patch locations) that have no neighbouring row of
    the choice on their page, so the page blend check cannot judge them (DESIGN.md v2 §3, §4:
    it judges runs of two or more neighbouring rows of one length). In reading order. The rule is
    the check's own (``measure_chart.blend_groups``), so START and the ending name the same strips
    whenever every chosen row is read whole on a chart with expected colours. What START cannot
    foresee is a neighbour that differs by less than ``measure_chart.BLEND_MIN_DIFF``: the check
    measures that difference on the map it fits to the READINGS, so it is known only once the
    rows are read, and the ending names such a strip (from the check's ``judged_rows``) where
    START did not. START never names a strip the check then judged."""
    from workflow.i1io.measure_chart import blend_groups
    want = set(locs or ())
    out: "list[str]" = []
    for page in (sheet or {}).get("pages", []) or []:
        rows = page.get("strips", []) or []
        chosen = {k: [q.get("loc") for q in rows[k]["patches"]] for k in range(len(rows))
                  if rows[k].get("patches") and all(
                      q.get("loc") in want for q in rows[k]["patches"])}
        judged = {r for g in blend_groups(chosen) for r in g}
        for k in sorted(chosen):
            if k in judged:
                continue
            label = str(strip_of(rows[k]["patches"][0]["loc"]) or "")
            if label and label not in out:
                out.append(label)
    return out
