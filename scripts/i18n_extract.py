#!/usr/bin/env python3
"""Extract tr() source strings and check catalog completeness.

Usage:
    python scripts/i18n_extract.py              # list all keys to stdout
    python scripts/i18n_extract.py --missing de # keys absent from de.json
    python scripts/i18n_extract.py --stale de   # de.json keys no longer in code
    python scripts/i18n_extract.py --stats de   # one-line coverage summary
    python scripts/i18n_extract.py --unwrapped  # literals that never reach tr()

The catalog key is the exact English source string passed to tr().
Both literal arguments (incl. implicitly concatenated) and module-level
string constants are resolved:  tr(_TT_TITLE_PRINT) contributes the
constant's value as a key.
"""
from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
#: `data/patch_db.py` translates the paper list's orientation word (B8-1640).
SCAN_DIRS = ("ui", "workflow", "core", "main.py", "data/patch_db.py")


def _python_files() -> "list[Path]":
    """Every source file both halves of this tool look at — one list, so the
    sweep for unwrapped literals can never cover less ground than the sweep for
    keys."""
    files: list[Path] = []
    for entry in SCAN_DIRS:
        p = ROOT / entry
        if p.is_file():
            files.append(p)
        else:
            files.extend(sorted(p.rglob("*.py")))
    return [f for f in files if "__pycache__" not in f.parts]


def extract_keys() -> set[str]:
    keys: set[str] = set()
    for f in _python_files():
        tree = ast.parse(f.read_text(encoding="utf-8"))
        # module-level NAME = "literal" assignments, for tr(NAME) resolution
        consts: dict[str, str] = {}
        for stmt in tree.body:
            if (isinstance(stmt, ast.Assign)
                    and len(stmt.targets) == 1
                    and isinstance(stmt.targets[0], ast.Name)
                    and isinstance(stmt.value, ast.Constant)
                    and isinstance(stmt.value.value, str)):
                consts[stmt.targets[0].id] = stmt.value.value
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id == "tr"
                    and node.args):
                continue
            arg = node.args[0]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                keys.add(arg.value)
            elif isinstance(arg, ast.Name) and arg.id in consts:
                keys.add(consts[arg.id])
    keys |= _message_catalogue_keys()
    keys |= _compliance_set_keys()
    keys |= _dual_scan_reason_keys()
    keys |= _gamut_tool_reason_keys()
    keys |= _report_type_keys()
    keys |= _reference_set_keys()
    keys |= _parameter_file_filter_keys()
    return keys


def _parameter_file_filter_keys() -> set[str]:
    """The file-type filters of `data/parameters.yaml`'s file parameters.

    `ParameterWidget._browse` opens its file dialog with `tr(filt)`, the
    `filter:` value of the parameter (4.3.16): a tr() on a variable, which the
    AST walk cannot see, and the parameters overlay does not carry a filter.
    Read from the YAML itself so a new file parameter's filter is a key the
    day it is added."""
    try:
        import yaml
        data = yaml.safe_load((ROOT / "data" / "parameters.yaml")
                              .read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        print(f"warning: could not read data/parameters.yaml ({exc})",
              file=sys.stderr)
        return set()
    out: set[str] = set()

    def walk(node) -> None:
        if isinstance(node, dict):
            flt = node.get("filter")
            if node.get("type") == "file_path" and isinstance(flt, str) and flt:
                out.add(flt)
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(data)
    return out


def _reference_set_keys() -> set[str]:
    """The Measurement Report's reference sets (#182): group labels, per-set
    labels and blurbs, and the refusal sentences are data in
    `workflow/reference_sets.py` and reach the screen through `tr()` on a
    variable, which the AST walk above cannot see. Swept from the module for
    the same reason `_compliance_set_keys` sweeps its neighbour."""
    try:
        from workflow import reference_sets as refs
    except Exception as exc:  # noqa: BLE001
        print(f"warning: could not import workflow.reference_sets ({exc})",
              file=sys.stderr)
        return set()
    out: set[str] = set(refs.GROUP_LABELS.values())
    out |= set(refs.REFUSAL_REASONS.values())
    for s in refs.available():
        out.add(s.label)
        if s.blurb:
            out.add(s.blurb)
    return out


def _gamut_tool_reason_keys() -> set[str]:
    """What iccgamut and viewgam said, in plain words (4.3.123): the texts of
    their two pattern tables, shown through `tr(fmt)`, which the AST walk
    cannot see. (viewgam's warnings are its own words, "{0}", and stay.)"""
    try:
        from workflow.gamut_viewer import _ICCGAMUT_ERROR_PATTERNS as a
        from workflow.viewgam_runner import _VIEWGAM_ERROR_PATTERNS as b
    except Exception as exc:  # noqa: BLE001
        print(f"warning: could not import the gamut runners ({exc})",
              file=sys.stderr)
        return set()
    return {fmt for _pattern, _key, fmt in (*a, *b)}


def _dual_scan_reason_keys() -> set[str]:
    """The X-Rite i1Pro 2 dual scan's reason and note sentences (UI step,
    2026-11-18): drafts in `workflow/dual_scan/reasons.py` (no tr() there on
    purpose), shown through `session.reason_sentence`'s `tr(REASONS[id])`,
    which the AST walk cannot see. Only the ids the Measure tab can show
    (`session.SHOWN_REASONS`, `SHOWN_NOTES`)."""
    try:
        from workflow.dual_scan import reasons as r
        from workflow.dual_scan import session as s
    except Exception as exc:  # noqa: BLE001
        print(f"warning: could not import workflow.dual_scan ({exc})",
              file=sys.stderr)
        return set()
    return ({r.REASONS[k] for k in s.SHOWN_REASONS}
            | {r.NOTES[k] for k in s.SHOWN_NOTES})


def _compliance_set_keys() -> set[str]:
    """The Measurement Report's limit-set table (#182): row labels, row notes,
    set labels, set blurbs and group labels are data in
    `workflow/compliance_sets.py` and reach the screen through `tr(row.label)`,
    an attribute the AST walk above cannot see. Swept from the module itself,
    like the message catalogue, so nothing has to be remembered."""
    try:
        from workflow import compliance_sets as cs
    except Exception as exc:  # noqa: BLE001
        print(f"warning: could not import workflow.compliance_sets ({exc})",
              file=sys.stderr)
        return set()
    out: set[str] = set()
    for row in cs.ROWS:
        out.add(row.label)
        if row.note:
            out.add(row.note)
        # …AND THE TWO HALVES OF THE ROW'S HELP ICON (Knut, 2026-09-14), which
        # reach the screen the same invisible way, through `tr(row.blurb)`.
        # Without this sweep thirty descriptions and eleven conditions would
        # ship English in twelve languages and nothing would say so: the
        # everyday tier noticed only the THREE frame strings around them,
        # because those are the only ones written as literals.
        if row.blurb:
            out.add(row.blurb)
        if row.detect:
            out.add(row.detect)
        if row.remedy:
            out.add(row.remedy)
        # Knut, #182 5841606710: how a row relates to its family
        if getattr(row, "relation", ""):
            out.add(row.relation)
    # The two halves of the grey rows' lever (`tr(remedy_for(...))`), a tr()
    # on a variable. (K61: the within-gamut names are no longer keys of their
    # own; the report window translates the label and "(within gamut)" apart.)
    out.add(cs._R_GREY_RAMP_DEVICE)
    out.add(cs._R_GREY_RAMP_AIMS)
    # K40-2: the same two halves of the tone row's lever
    out.add(cs._R_RAMPS_DEVICE)
    out.add(cs._R_RAMPS_AIMS)
    for st in cs.SETS:
        out.add(st.label)
        if st.blurb:
            out.add(st.blurb)
    out |= set(cs.GROUP_LABELS.values())
    out |= set(cs.SUMMARY_REASONS.values())        # the Overall sentences (review F6)
    # Reached as `tr(STANDARD_CAVEAT)`, a tr() ON A VARIABLE, which this
    # extractor cannot see by design. Named here so the sentence is
    # translated rather than silently English in twelve languages.
    # TWO KEYS SINCE 2026-09-22. The caveat is printed whole where there
    # is room and as its second half alone on the one-page summary, so
    # each half is translated separately and the JOIN is not a key.
    out.add(cs.STANDARD_CAVEAT_APPLIED)
    out.add(cs.STANDARD_CAVEAT_PROOF)
    return out


def _report_type_keys() -> set[str]:
    """The Measurement Report's six TYPE names and the line under each
    (#182 D28). Data in `workflow/measurement_report.py`, reaching the screen
    through `tr(name)`, which the AST walk cannot see. Same shape as the limit
    sets above, swept the same way, so a seventh type is translated the day it
    is added rather than the day somebody notices."""
    try:
        from workflow import measurement_report as mr
    except Exception as exc:  # noqa: BLE001
        print(f"warning: could not import workflow.measurement_report ({exc})",
              file=sys.stderr)
        return set()
    out: set[str] = {mr.REPORT_TYPE_MENU_HEADING}
    for _tid, name, blurb, _built in mr.REPORT_TYPE_MENU:
        out.add(name)
        if blurb:
            out.add(blurb)
    return out


# ---------------------------------------------------------------------------
# The blind spot: a literal that never reaches tr() at all
# ---------------------------------------------------------------------------
#
# `extract_keys` collects `tr(...)` calls, so "0 missing" only ever meant
# "everything already wrapped has a translation". It said exactly that while
# `ui/scan_grid_marquee.py` painted "Load a scan of the printed chart" as a
# bare literal, in English, in all thirteen languages — found by a person
# looking at a German window on Windows, not by this tool (2026-09-03).
#
# So the tool now also looks for the other shape: a string LITERAL handed
# straight to a call that puts text on screen. That is a different question
# from "is this key translated", it needs its own answer, and it cannot be
# perfect — which is why the allow-list below is explicit rather than clever.

#: Text sinks and WHICH argument of each is the text the user reads. A sink
#: not listed here is not swept; a wrong index is worse than a missing one,
#: because it makes the sweep quietly report on the wrong string.
_TEXT_SINKS = {
    "setText": (0,), "setWindowTitle": (0,), "setTitle": (0,),
    "setPlaceholderText": (0,), "setToolTip": (0,), "setStatusTip": (0,),
    "setWhatsThis": (0,), "setLabelText": (0,), "setInformativeText": (0,),
    "setDetailedText": (0,), "setSuffix": (0,), "setPrefix": (0,),
    "setHtml": (0,), "setPlainText": (0,), "setMarkdown": (0,),
    "setAccessibleName": (0,), "setAccessibleDescription": (0,),
    "addItem": (0,), "addTab": (1,), "addAction": (0,),
    "insertItem": (1,), "insertTab": (2,),
    "setItemText": (1,), "setTabText": (1,), "setTabToolTip": (1,),
    # ChromIQ's OWN text sinks. Qt's are not the whole surface: eight progress
    # labels ("Build Profile", "Applying calibration…") were painted from bare
    # literals through `SpectrumProgress.set_label`, and no sweep of Qt method
    # names would ever have reached them. Found by grepping ui/ for
    # `def set_…(self, label|text|title|…)`; a new one of those belongs here.
    "set_label": (0, 1), "set_content": (0, 1), "set_caption": (0,),
    "set_notice": (0,), "set_banner": (0,), "set_tooltip": (0, 1),
    "set_chart_notice": (0,), "set_primary_label": (0,),
    "set_display_text": (0, 1, 2), "set_status": (0,),
}
#: Widgets whose first constructor argument is the label the user reads.
_TEXT_CTORS = {
    "QLabel", "QPushButton", "QCheckBox", "QRadioButton", "QGroupBox",
    "QAction", "QToolButton", "QCommandLinkButton", "QRadioButton",
}
#: `QMessageBox.warning(parent, title, text)` and friends. Keyed by the
#: RECEIVER as well as the method, because `log.warning("…%s")` is the same
#: method name on a logger and is not user-facing at all — sweeping it caught
#: 380 logging calls and buried the eight real hits.
_DIALOG_CALLS = {
    ("QMessageBox", "warning"): (1, 2),
    ("QMessageBox", "information"): (1, 2),
    ("QMessageBox", "critical"): (1, 2),
    ("QMessageBox", "question"): (1, 2),
    ("QMessageBox", "about"): (1, 2),
    ("QInputDialog", "getText"): (1, 2),
    ("QInputDialog", "getItem"): (1, 2),
    ("QFileDialog", "getOpenFileName"): (1,),
    ("QFileDialog", "getSaveFileName"): (1,),
    ("QFileDialog", "getExistingDirectory"): (1,),
}
#: ChromIQ's own file dialogs, `ui.widgets.open_file_dialog(parent, title,
#: name_filter)` and its three siblings: every file dialog in the app goes
#: through them, and none of them is a `QFileDialog` call, so thirty titles
#: and filters were swept by nothing until 4.3.16. Called by bare name or as
#: `widgets.open_file_dialog`. `tests/test_every_file_dialog_title_and_
#: filter_is_translated.py` also follows variables, constants and wrappers.
_FILE_DIALOG_HELPERS = {
    "open_file_dialog": (1, 2), "open_files_dialog": (1, 2),
    "save_file_dialog": (1, 2), "open_dir_dialog": (1,),
}
#: `painter.drawText(rect, flags, text)` — the shape the missed string used.
#: Swept by method name alone: no logger has a `drawText`.
_DRAW_TEXT = "drawText"

#: An identifier, a key, a file extension, a stylesheet — not a sentence.
#:
#: `^\s*<` USED TO BE IN HERE, and it meant that a sentence beginning with a
#: tag was read as "markup" and waved through. ChromIQ's rich-text windows open
#: with `<b>` as a matter of course, so the rule was excusing exactly the
#: strings it should have been reading. Markup is now stripped and the WORDS
#: are judged (`_prose`), which still rejects a bare `<br>` or a stylesheet
#: while seeing `<b>The reads could not be averaged.</b>` for what it is.
_NOT_TEXT = re.compile(r"""
      ^[a-z0-9_.-]+$           # snake_case key, extension, css class
    | %[sdrf]                  # a logging/printf format
    | ://                      # a URL
""", re.X)

#: A tag, and a CSS declaration block, so `_prose` can take them out.
_TAG = re.compile(r"<[^>]*>")
_CSS = re.compile(r"[#.\w-]*\s*\{[^}]*\}")


def _prose(s: str) -> str:
    """*s* with its markup and its stylesheet rules removed."""
    return _TAG.sub(" ", _CSS.sub(" ", s))

#: Strings that ARE handed to a text sink and are deliberately not translated.
#: Every entry needs the reason, because an allow-list with no reasons becomes
#: the place unwrapped strings go to hide.
UNTRANSLATED_ON_PURPOSE = {
    # A unit symbol. "dpi" and "patches" are the same word in every catalogue
    # ChromIQ ships, and a suffix is appended to a number by the spin box.
    " dpi",
    " patches",
    # The program that builds the profile, by its own name (before its first
    # step is known, on the build's progress bar).
    "ArgyllCMS",
    # The name of a file format, as its own vendor spells it.
    "Excel (XLSX)",
    # A tool's own command line, echoed so the user can copy it. The second is
    # the same preview with the real arguments joined onto it; it only became
    # visible when the sweep learned to look through `+` concatenation.
    "colprof …",
    "colprof ",
    # The product word-mark, drawn as artwork in the masthead and the splash.
    # `ChromIQ` is not translated anywhere, and these two are set in the logo's
    # own letterforms; a longer word in another language does not fit the mark.
    "PRINTER PROFILING",
    "Printer profiling with ArgyllCMS",
    "Chrom",
    "IQ",
    # A GLYPH, not a word: the dictionary icon on the Welcome card draws a big
    # "Aa" over an accent underline. It is the shape of two letters, and it is
    # "Aa" in every language ChromIQ ships.
    "Aa",
    # UNIT SYMBOLS, appended to a number by a spin box. Millimetres, points and
    # CIE ΔE are written the same way in all thirteen catalogues, and a spin
    # box's suffix is not a sentence — translating it would only give somebody
    # the chance to get a unit wrong.
    " mm",
    " pt",
    " ΔE",
    " ΔE*ab",
    # The name of a file format, as its own spec spells it. `Excel (XLSX)`
    # above is the same case.
    "CSV",
}


def _sink_positions(node):
    """Which of *node*'s arguments hold text a user reads, or ()."""
    func = node.func
    if isinstance(func, ast.Name):
        if func.id in _FILE_DIALOG_HELPERS:
            return _FILE_DIALOG_HELPERS[func.id]
        return (0,) if func.id in _TEXT_CTORS else ()
    if not isinstance(func, ast.Attribute):
        return ()
    if func.attr in _FILE_DIALOG_HELPERS:
        return _FILE_DIALOG_HELPERS[func.attr]
    recv = func.value
    recv_name = (recv.id if isinstance(recv, ast.Name)
                 else recv.attr if isinstance(recv, ast.Attribute) else "")
    hit = _DIALOG_CALLS.get((recv_name, func.attr))
    if hit is not None:
        return hit
    if func.attr == _DRAW_TEXT:
        # The text is the LAST argument in every overload Qt offers.
        return (len(node.args) - 1,) if node.args else ()
    return _TEXT_SINKS.get(func.attr, ())


def is_user_facing_text(s: str) -> bool:
    """Whether *s* is a sentence a person reads, rather than a token."""
    if len(s) < 2:
        return False
    if not any(c.isalpha() for c in s):
        return False
    if _NOT_TEXT.search(s):
        return False
    # A string that is ALL markup carries nothing to translate; one that opens
    # with a tag and then says something does.
    words = _prose(s).strip()
    if len(words) < 2 or not any(c.isalpha() for c in words):
        return False
    return True


def _literal_leaves(node):
    """Every ``str`` constant in *node*, looking through ``+`` concatenation.

    A `tr(...)` call, a variable or an f-string yields nothing, which is the
    point: those are either already translated or not a literal at all.
    """
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        yield node
    elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        yield from _literal_leaves(node.left)
        yield from _literal_leaves(node.right)


def unwrapped_literals():
    """Every string literal handed straight to a text sink, never through tr().

    Returns ``[(relative path, line, sink, argument index, text), …]``, sorted.
    """
    out = []
    for f in _python_files():
        try:
            tree = ast.parse(f.read_text(encoding="utf-8"))
        except SyntaxError:                    # pragma: no cover — defensive
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            for i in _sink_positions(node):
                if not 0 <= i < len(node.args):
                    continue
                # EVERY LITERAL IN THE ARGUMENT, not just a bare one.
                # `QLabel("<b>…</b>" + detail + "…")` is a BinOp, so the old
                # `isinstance(a, ast.Constant)` skipped the whole argument and
                # with it two sentences that then shipped in English to eleven
                # languages. Adjacent literals are folded by the parser already;
                # it is the `+` that hid them.
                for a in _literal_leaves(node.args[i]):
                    if a.value in UNTRANSLATED_ON_PURPOSE:
                        continue
                    if not is_user_facing_text(a.value):
                        continue
                    name = (node.func.id if isinstance(node.func, ast.Name)
                            else node.func.attr)
                    out.append((f.relative_to(ROOT).as_posix(), a.lineno,
                                name, i, a.value))
    return sorted(out)


def _message_catalogue_keys() -> set[str]:
    """Every text in ``workflow/measurement_messages.py``.

    That module holds the reviewed §M catalogue and hands its strings to
    ``tr()`` as ``tr(self.body)`` — an attribute, not a literal, so the walk
    above cannot see any of them. Without this the whole catalogue silently
    dropped out of the translations: 4009 keys became 3966, and every window in
    the Measurement Management model would have shown English in every
    language. Read the values from the module itself rather than trying to
    pattern-match the source, so a new message cannot be missed.
    """
    sys.path.insert(0, str(ROOT))
    try:
        from workflow import measurement_messages as mm
    except Exception as exc:      # noqa: BLE001 — never break the extractor
        print(f"# WARNING: message catalogue not readable: {exc}",
              file=sys.stderr)
        return set()

    out: set[str] = set()
    for msg in mm.CATALOGUE.values():
        out.add(msg.title)
        out.add(msg.body)
        if msg.body_one:
            out.add(msg.body_one)
        if getattr(msg, "title_one", None):
            out.add(msg.title_one)
        if getattr(msg, "body_two", None):
            out.add(msg.body_two)
    out |= set(mm.FRAGMENTS.values())
    # EVERY STRING CONSTANT IN THE MODULE, not a hand-kept list of names.
    #
    # The list this replaces named ten of them, and the module now holds
    # twenty-eight. Three were missing when it was swept programmatically on
    # 2026-09-02: `M_CHART_CORRUPT_WITH_PROFILE`, which is handed to `tr()` at
    # two call sites in the Create Chart tab and had therefore been showing
    # English in all twelve translated languages since it was written, and the
    # two `{runs_line}` sentences of M-CAL-REPLACE-MEASURED, added that day.
    #
    # This is the blind spot the module's own comments already warn about:
    # `tr(NAME)` passes an attribute, not a literal, so the AST walk cannot see
    # it and the only protection was somebody remembering to edit this file.
    # Nobody did, twice. A sweep cannot forget.
    #
    # Fragments are message text by construction here: this module holds
    # nothing else. Anything added to it that is NOT for the screen would need
    # a leading double underscore, which is excluded below.
    out |= {v for k, v in vars(mm).items()
            if isinstance(v, str) and not k.startswith("__")
            and (k.startswith("M_") or k.startswith("_"))}
    # AND THE TEXTS KEPT IN A DICT, which the sweep above could not see: the
    # eight "cannot tell" sentences of 4.3.32 (`_TURNED_GRID_COLOURS_UNSURE`)
    # showed English in every language until the 4.3.32 review found it.
    out |= {t for k, v in vars(mm).items()
            if isinstance(v, dict) and k.startswith("_")
            and not k.startswith("__") and v
            and all(isinstance(t, str) for t in v.values())
            for t in v.values()}
    return out


def load_catalog(code: str) -> dict[str, str]:
    path = ROOT / "data" / "i18n" / f"{code}.json"
    with open(path, encoding="utf-8") as f:
        return {k: v for k, v in json.load(f).items() if not k.startswith("@")}


def main() -> int:
    args = sys.argv[1:]
    keys = extract_keys()
    if not args:
        for k in sorted(keys):
            print(json.dumps(k, ensure_ascii=False))
        print(f"# {len(keys)} keys", file=sys.stderr)
        return 0
    if args[0] == "--unwrapped":
        hits = unwrapped_literals()
        for path, line, sink, arg, text in hits:
            print(f"{path}:{line}: {sink}(arg{arg}) "
                  f"{json.dumps(text, ensure_ascii=False)}")
        print(f"# {len(hits)} user-facing literals never reach tr()",
              file=sys.stderr)
        return 1 if hits else 0
    mode, code = args[0], args[1]
    catalog = load_catalog(code)
    if mode == "--missing":
        missing = sorted(keys - set(catalog))
        for k in missing:
            print(json.dumps(k, ensure_ascii=False))
        print(f"# {len(missing)} missing of {len(keys)}", file=sys.stderr)
        return 1 if missing else 0
    if mode == "--stale":
        stale = sorted(set(catalog) - keys)
        for k in stale:
            print(json.dumps(k, ensure_ascii=False))
        print(f"# {len(stale)} stale", file=sys.stderr)
        return 0
    if mode == "--stats":
        done = len(keys & set(catalog))
        print(f"{code}: {done}/{len(keys)} translated "
              f"({100 * done / max(1, len(keys)):.1f}%), "
              f"{len(set(catalog) - keys)} stale")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
