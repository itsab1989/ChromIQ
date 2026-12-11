"""Translation faults that `test_i18n.py` cannot see.

That file guards the things a *missing* translation breaks: completeness, stale
keys, `{placeholder}` parity, and the length budget for short labels. This one
guards the things a *present but damaged* translation breaks — the quiet faults,
which are the ones that survived into shipped releases:

* **Log prefixes rendered inconsistently.** Found 2026-08-07 in **every one of
  the twelve languages**, with the same 16/2 split, so it dated from the original
  pass: 16 strings kept `[ERROR]` and 2 translated it. One log would print
  `[ERROR]` on one line and `[FOUT]` on the next. Nothing failed; it just looked
  broken.

* **A dropped HTML tag.** `<b>`/`<i>` are how these help texts mark a button's
  name. Losing one silently un-marks it, and Qt renders the rest fine, so no
  test notices.

* **Glossary drift.** Dutch carried 61 occurrences of "patch/patches" against
  441 correct "meetveld/meetvelden" — including a help text naming a control
  "Patches" when the Dutch UI labels it "Meetvelden", so the reader was told to
  look for something that is not on screen.

`scripts/i18n_verify_batch.py` is the same logic as a report, for use while
translating. These tests are the gate.

**Why the exclusions below are exclusions and not oversights.** Four checks were
tried first and removed, each after it flagged correct work:

* comparing `{placeholder}` *multisets* — English saying `{side}` twice where a
  translation says it once is a better sentence, and `str.format` does not mind;
* HTML-entity parity — `"Printers &amp; Scanners"` becoming `"Printers en
  scanners"` is the actual Dutch name of that macOS pane;
* `&&` preservation — `"Apply && save"` becoming `"Applica e salva"` is Italian
  using the word, correctly;
* newline parity — a longer sentence gaining a manual break is re-wrapping, and
  it fires 18–53 times per language, essentially all benign.

A check that reports correct work as a fault is worse than no check: it trains
whoever reads it to skip the whole list.
"""
from __future__ import annotations

import difflib
import json
import os
import re
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

I18N = Path(__file__).resolve().parent.parent / "data" / "i18n"

CODES = sorted(p.stem for p in I18N.glob("*.json")
               if not p.name.startswith("parameters"))

_HTML = re.compile(
    r"</?(?:b|i|u|br|p|span|div|font|sub|sup|small|big|hr|ul|ol|li|table|tr|td|th|a|code|pre)"
    r"(?:\s[^>]*)?/?>", re.I)
#: Any bracketed log tag, not the four that were listed here until
#: 2026-09-07. `[WARNING]`, `[NOTE]`, `[STOPPED]`, `[BUSY]`, `[Report]`
#: and `[Engine]` were invisible to this rule, and that is where the mix
#: was: 221 values across all twelve languages translated a tag while 523
#: left it alone, with `[ERROR]` kept and `[WARNING]` translated in the
#: same log widget. Every language was inconsistent with itself.
_LOGP = re.compile(r"^\[[A-Za-z]{2,12}\]")
_BRACE = re.compile(r"\{[^}]*\}")
_QUOTED = re.compile(r"'[^'\n]{0,80}'|\"[^\"\n]{0,80}\"|„[^“”\n]{0,80}[“”]"
                     # Curly quotes too. Missing them made the check flag the
                     # run's literal “chart” folder as Dutch glossary drift —
                     # it is a filesystem path, not the word "chart". The
                     # translator worked around it by switching to straight
                     # quotes, which is the check dictating the prose; the
                     # dominant Dutch style is curly (283 against 75).
                     r"|“[^”\n]{0,80}”|‘[^’\n]{0,80}’"
                     # A short parenthetical glosses the English term on
                     # purpose: „Feldsatz (Patch-Set)“. Bounded so a full
                     # English sentence in brackets is still caught.
                     r"|\([^()\n]{0,30}\)")

#: Japanese and Chinese mark a UI element's name with corner brackets 「…」 where
#: English uses <i>…</i>. That is the correct convention in those languages, so
#: an <i> missing from a translation that uses them is not a lost tag.
_CJK_QUOTE = re.compile(r"[「」『』]")
_CJK = {"ja", "zh_CN"}

#: Terms a language has settled on. The English word inside a translation means
#: the glossary drifted. Only languages with a recorded decision are listed.
#: A translation can be almost entirely English and still count as done, because
#: the placeholder scan only catches value == key. One German entry was 95%
#: identical to its source — a stale copy of an OLDER English text, still telling
#: the user to reopen a chart "from Print or Measure" long after the English had
#: replaced that wording. Coverage read 100% and nothing flagged it.
_NEAR_ENGLISH = 0.85
_MIN_LEN = 80

#: The two keys that are legitimately near-identical in every language, listed
#: explicitly rather than detected. A heuristic was tried — "mostly punctuation
#: and placeholders" — and it is exactly the kind of clever rule that quietly
#: stops matching. Both are dominated by things that must not be translated:
_NEAR_ENGLISH_OK = (
    # The Barbieri chart's two log lines (a Beta, 2026-11-24): a product and
    # program names ("Barbieri Spectro 100xy", "Spectro32", "Gateway"),
    # filled-in parts and units; only a few short words are translatable.
    "Barbieri Spectro 100xy chart (Beta): opening {opening}",
    "Barbieri page {page}: grid {cols} x {rows}",
    "{name}.ti1, {name}.ti2",          # a file listing: placeholders + extensions
    "Built on ArgyllCMS by Graeme Gill",   # the credits line: proper nouns
    # The version/author line: proper nouns plus the website anchor's HTML —
    # only "Created by" and the link word are translatable at all.
    "ChromIQ v{APP_VERSION} · Created by Sebastian Reiprich",
    # Three file-dialog filters (4.3.16), which are mostly file patterns and
    # format names that are never translated ("TI3 (*.ti3)", "i1Profiler
    # CGATS (*.txt)"); only the first label and "All files" are words. In
    # German, French and Dutch "Scans" is the word too.
    "Measurements (*.ti3 *.mxf *.txt *.cxf);;TI3 (*.ti3);;",
    "Patch sets (*.ti1 *.txt *.pxf);;TI1 (*.ti1);;",
    "Scans and photographs (*.tif *.tiff *.jpg *.jpeg *.png);;",
    # The DCP Beta's scan filter (2026-12-11, #223): the same, with the 27
    # raw-photo patterns written out; only "raw photos" and "All files" are
    # words, and German, French and Dutch say "Scans" and "raw" too.
    "Scans, photographs and raw photos (*.tif *.tiff *.jpg *.jpeg *.png",
    # The layout engine summary (4.3.19): a fixed tag, placeholders filled
    # with translated phrases and the panel's own "Seed:" label, and
    # punctuation. Japanese and Chinese change only the brackets and commas.
    "[ChromIQ layout engine] {patches} ({steps}×{passes}), {pages}, ",
)

_GLOSSARY = {
    "nl": ("patch", "patches", "spacer", "spacers", "chart", "charts"),
    "de": ("patch", "patches", "spacer", "spacers"),
}


def _pairs(code: str):
    j = json.loads((I18N / f"{code}.json").read_text(encoding="utf-8"))
    return [(k, v) for k, v in j.items() if not k.startswith("@") and v != k]


@pytest.mark.parametrize("code", CODES)
def test_log_prefixes_are_handled_the_same_way_throughout(code):
    """All kept in English, or all translated — never a mix in one language.

    It compares the TAG, not merely whether one is there. Until 2026-09-07 the
    check asked whether the value still began with `[INFO]`, `[OK]`, `[WARN]`
    or `[ERROR]`, which meant a translated `[HINWEIS]` counted as "changed"
    only because it was not one of those four — so widening the pattern to any
    bracketed tag would have made every translation look kept. Reading the tag
    out of both and comparing them says what the rule actually means.
    """
    kept, changed = [], []
    for k, v in _pairs(code):
        want = _LOGP.match(k)
        if not want:
            continue
        got = _LOGP.match(v)
        (kept if got and got.group(0) == want.group(0)
         else changed).append(k)
    assert not (kept and changed), (
        f"{code}: {len(kept)} strings keep the English log prefix and "
        f"{len(changed)} translate it, so one log prints two different tags. "
        f"The project rule is to keep the tag in English: it is a log "
        f"prefix, not prose, and 523 of the 744 already did. "
        f"First offender: {changed[0][:70]!r}"
    )


@pytest.mark.parametrize("code", CODES)
def test_html_markup_survives_translation(code):
    """A dropped <b> or <i> silently un-marks a button name."""
    bad = []
    for k, v in _pairs(code):
        want, got = _HTML.findall(k.lower()), _HTML.findall(v.lower())
        if want == got:
            continue
        if code in _CJK and _CJK_QUOTE.search(v):
            continue      # corner brackets stand in for <i> — see the note above
        bad.append(f"{k[:60]!r}: {want} -> {got}")
    assert not bad, (
        f"{code}: {len(bad)} translation(s) changed their HTML markup:\n  "
        + "\n  ".join(bad[:5])
    )


@pytest.mark.parametrize("code", sorted(_GLOSSARY))
def test_the_agreed_terminology_is_used_throughout(code):
    """An English term left in a translation that has decided on its own word.

    Quoted English and `{placeholders}` are skipped: a gloss („patches“) teaches
    the reader the English word on purpose, ArgyllCMS's own messages
    ('not enough patches read') stay English whatever the interface language,
    and `{patches}` is a variable name that must never be translated.
    """
    terms = _GLOSSARY[code]
    pattern = re.compile(rf"\b(?:{'|'.join(re.escape(t) for t in terms)})\b", re.I)
    bad = []
    for k, v in _pairs(code):
        prose = _QUOTED.sub(" ", _BRACE.sub(" ", v))
        m = pattern.search(prose)
        if m:
            bad.append(f"{k[:55]!r} still says {m.group(0)!r}")
    assert not bad, (
        f"{code}: {len(bad)} translation(s) use an English term this language "
        f"has replaced:\n  " + "\n  ".join(bad[:5])
    )


@pytest.mark.parametrize("code", CODES)
def test_no_translation_is_still_english(code):
    """A value nearly identical to its key is a stale copy, not a translation.

    It passes every other check: the key exists, the placeholders match, and
    because ``value != key`` the coverage report counts it as done. The one real
    case was German text describing behaviour the English had already replaced.
    """
    bad = []
    for k, v in _pairs(code):
        if len(k) < _MIN_LEN or k.startswith(_NEAR_ENGLISH_OK):
            continue
        if difflib.SequenceMatcher(None, k, v).ratio() > _NEAR_ENGLISH:
            bad.append(k[:70])
    assert not bad, (
        f"{code}: {len(bad)} entr(y/ies) are still essentially the English "
        f"source:\n  " + "\n  ".join(bad[:5])
    )


# ---------------------------------------------------------------------------
# The label column, which no test was watching
# ---------------------------------------------------------------------------
#
# `scripts/i18n_check_name_widths.py` has existed for a while and was never
# wired into the suite, so it only ran when somebody remembered. They did not:
# Polish shipped a parameter name at 195px and Russian one at 189px against a
# 188px column, both clipped behind the row's control, and both found by a
# translator running the script by hand rather than by CI.
#
# A translated name is the one thing that cannot be checked by reading the
# English, because the overflow depends on the font measuring the translated
# text. That makes it exactly the kind of check that has to be automatic.

_LABEL_BUDGET = 188      # the column is a fixed 190, with a little slack
_CHECKBOX_BUDGET = 163   # same column, minus the checkbox indicator


@pytest.mark.parametrize("code", CODES)
def test_translated_parameter_names_fit_their_column(code, qapp):
    """A name wider than its column must ELIDE and still be readable in full.

    THIS USED TO SAY "not one name may be wider than the column", and that was
    the wrong question. The column is a hard 190 px so every control below it
    lines up, the pane it sits in is locked to 580 px, and there is nowhere for
    a wider column to go — so the rule amounted to "no language may need more
    room than English", which is not a property a translation can be asked for.
    Ukrainian put 22 names over it (widest `colprof -S` at 332 px of 163,
    2026-09-21) and every one of them was a fact about the COLUMN.

    So the column now elides and hands the reader the whole name as a tooltip
    (`ElidingLabel` / `ElidingCheckBox`), and what is asked here is the thing
    that actually protects the reader: a name too wide for its column is shown
    with an ellipsis rather than sliced at the frame, the full name is one
    hover away, and `text()` still answers with the whole of it. That holds for
    every language including the next one, which a width budget never did.

    MUTATION: put `QLabel` / `QCheckBox` back in `ui/parameter_widget.py` and
    this goes red for every language that overflows the column.
    """
    from _fontcheck import skip_without_fonts
    skip_without_fonts()                 # column-fit pivots on real text widths
    import yaml

    from core import i18n
    from core.resource_path import resource_path
    from PyQt6.QtWidgets import QLabel
    from ui.parameter_widget import ParameterWidget

    # ALWAYS restore, and restore to what current_language() actually reports.
    # The first version read a "_LANG" attribute that does not exist (the module
    # calls it _language), so `previous` was None, the finally block skipped the
    # restore, and the language leaked into every test that ran afterwards —
    # 11 failures across the suite, in files with nothing to do with i18n.
    previous = i18n.current_language()
    try:
        i18n.set_language(code)
        with open(resource_path("data/parameters.yaml"), encoding="utf-8") as fh:
            params = i18n.translate_parameters(yaml.safe_load(fh)["parameters"])
        metrics = QLabel("x").fontMetrics()
        over = []
        for tool, defs in params.items():
            for p in defs:
                expert = bool(p.get("expert_only"))
                if expert and p.get("type") == "boolean":
                    continue          # free-width checkbox row
                budget = _CHECKBOX_BUDGET if expert else _LABEL_BUDGET
                width = metrics.horizontalAdvance(p["name"] + ":")
                if width > budget:
                    over.append((tool, p, width, budget))

        # Every one of them, on a REAL row built the way the tab builds it.
        bad = []
        for tool, p, width, budget in over:
            row = ParameterWidget(dict(p))
            row.resize(560, 32)
            row.show()
            qapp.processEvents()
            w = row._enable_check if p.get("expert_only") else row._label
            full = p["name"] + ":"
            painted = type(w).__mro__[1].text(w)     # what Qt will paint
            if w.text() != full:
                bad.append(f"{tool} {p['flag']}: text() is not the full name")
            elif painted == full:
                pass            # it fits after all; the style gave it room
            elif "…" not in painted and "(...)" not in painted:
                bad.append(f"{tool} {p['flag']} ({width}px of {budget}): "
                           f"cut off without an ellipsis: {painted!r}")
            elif w.toolTip() != full:
                bad.append(f"{tool} {p['flag']}: elided to {painted!r} and the "
                           f"full name is not offered as a tooltip")
            row.hide()
            row.deleteLater()
        qapp.processEvents()
        assert not bad, (
            f"{code}: {len(bad)} of {len(over)} parameter name(s) wider than "
            f"the label column are not handled:\n  " + "\n  ".join(bad)
        )
    finally:
        i18n.set_language(previous)
