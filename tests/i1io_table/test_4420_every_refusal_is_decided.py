"""4.3.120 (review of the refused rows, S2-1): EVERY REASON a row can be refused for is decided in one
table (workflow/i1io/table/refusals.py): may it say something about where the paper lies? Only then
are the rows read before it doubted.

The sources are searched for the places a reason comes from. A new reason that is not in the table
makes this red, and so does a new place that gives one in a way this search does not know."""
from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

from workflow.i1io.table import dual_rows, identity, job, reader, refusals, spot, strip

ROOT = Path(job.__file__).resolve().parents[3]
HELPER = ROOT / "native" / "chartread_helper"

#: what may say that the paper lies elsewhere, by this test's own word
PLACE = {"strip_placement_not_confirmed", "strip_row_not_in_its_place", "row_not_in_its_place",
         "row_not_of_this_piece", "page_not_where_aimed", "strip_patch_not_on_one_colour",
         "strip_patch_implausible", "reading_implausible"}
DOUBT = {"lamp_pass_timing_off", "uv_pass_timing_off", "uv_pass_wrong_strip",
         "free_arm_moved_between_two_readings", "strip_failed"}

#: how a reason that is not written out reaches _RowFailed / _PatchFailed, and where it comes from:
#: {the expression: the names it can be}
_CUTS = "cut.reason"
GIVEN = {
    "exc.reason": "_ArrivedBeside",
    "f.reason": "_PatchFailed",
    "why": "plausible",
    "rid": "failure_id",
    _CUTS: "Cut",
    "cid": "_STRIP_CLEAN_IDS",
    "_strip_clean_id(res.why)": "_STRIP_CLEAN_IDS",
    "reason": "_refused_for_wavelength",
    "str(state.get('why') or 'dual_not_available')": "the helper",
    "str(comp.get('why') or 'uv_pass_missing')": "the helper",
}
#: the check rows' own answer: never kept, never about other rows (their page is another one)
CHECK_ROWS_ONLY = {"row_identity_in_doubt"}


def _calls(module, *names):
    for node in ast.walk(ast.parse(Path(module.__file__).read_text(encoding="utf-8"))):
        if isinstance(node, ast.Call) and getattr(node.func, "id", getattr(
                node.func, "attr", "")) in names:
            yield node


def _names(module, node):
    """The reasons an expression can be ({None}: not one this can work out)."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return {node.value}
    if isinstance(node, ast.IfExp):
        return _names(module, node.body) | _names(module, node.orelse)
    text = ast.unparse(node)
    if text in GIVEN:
        return set()
    if re.fullmatch(r"[A-Za-z_.]+", text):
        value = module
        for part in text.split("."):
            value = getattr(value, part, None)
        if isinstance(value, str):
            return {value}
    return {None}


def every_reason():
    out = {}

    def add(where, names):
        for n in names:
            out.setdefault(n, []).append(where)
    for c in _calls(job, "_RowFailed", "_PatchFailed", "_ArrivedBeside"):
        add(f"job.py:{c.lineno} {ast.unparse(c.args[0])}", _names(job, c.args[0]))
    for c in _calls(job, "_refused_for_wavelength"):
        add(f"job.py:{c.lineno}", _names(job, c.args[2]))
    # (what the names in GIVEN are set to, and what stands behind an "or")
    for n in ast.walk(ast.parse(Path(job.__file__).read_text(encoding="utf-8"))):
        if isinstance(n, ast.Assign) and ast.unparse(n.targets[0]) == "cid" \
                and isinstance(n.value, ast.Constant):
            add(f"job.py:{n.lineno}", {n.value.value})
    for text in GIVEN:
        add("the reading program's answer without a reason", set(re.findall(r"or '(\w+)'", text)))
    for mod in (strip, dual_rows):
        for c in _calls(mod, "Cut", "DualCut"):
            if ast.unparse(c.args[0]) != "True" and ast.unparse(c.args[1]) != "why":
                add(f"{mod.__name__}:{c.lineno}", _names(mod, c.args[1]))
    add("a dual row whose M1 and M2 were not written", {job.NOT_WRITTEN, "dual_conditions_missing"})
    add("_STRIP_CLEAN_IDS", {rid for _p, rid in job._STRIP_CLEAN_IDS} | {
        job._strip_clean_id("something nobody has a name for")})
    add("identity.REASONS", set(identity.REASONS))
    add("spot.ERROR_KIND_IDS", set(spot.ERROR_KIND_IDS.values()))
    src = Path(spot.__file__).read_text(encoding="utf-8")
    for name in ("failure_id", "plausible"):
        fn = next(n for n in ast.parse(src).body if getattr(n, "name", "") == name)
        for r in ast.walk(fn):
            if isinstance(r, ast.Constant) and isinstance(r.value, str) \
                    and re.fullmatch(r"(reading|reader|instrument|calibration)(_[a-z]+)+", r.value):
                add(f"spot.{name}", {r.value})
    # what the reading program's own dual scan answers with
    c1 = (HELPER / "chromiq_tablescan.c").read_text(encoding="utf-8", errors="replace")
    add("chromiq_tablescan.c", set(re.findall(r'\bwhy = "(\w+)"', c1))
        | set(re.findall(r'[?:] "(dual_\w+)"', c1)))
    c2 = (HELPER / "chromiq_dualscan.c").read_text(encoding="utf-8", errors="replace")
    for fn in ("cq_dual_check_rule", "cq_dual_pairing", "cq_dual_patch"):
        body = re.search(r"\n(?:static )?const char \*" + fn + r"\(.*?\n}", c2, re.S)
        assert body, fn
        add("chromiq_dualscan.c", set(re.findall(r'(?:return|why =) "(\w+)"', body.group(0))))
    return out


def test_every_reason_is_in_the_table():
    found = every_reason()
    assert None not in found, f"a reason comes from a place this test does not know: {found[None]}"
    missing = {k: v for k, v in found.items() if k not in refusals.REASONS | dict.fromkeys(
        CHECK_ROWS_ONLY)}
    assert not missing, f"decide these in workflow/i1io/table/refusals.py: {missing}"
    unknown = set(refusals.REASONS) - set(found)
    assert not unknown, f"no code gives these reasons (a typo?): {unknown}"
    assert len(found) > 55                             # (the search still finds them)


def test_what_the_table_says():
    by = {k: {r for r, (kind, _w) in refusals.REASONS.items() if kind == k}
          for k in (refusals.PLACE, refusals.OTHER, refusals.DOUBT)}
    assert by[refusals.PLACE] == PLACE and by[refusals.DOUBT] == DOUBT
    assert all(why.strip() for _k, why in refusals.REASONS.values())
    assert set(identity.REASONS) <= PLACE and set(job.PLACE_REASONS) <= PLACE
    assert job.KEEP_ROWS_AFTER == by[refusals.OTHER]
    for unknown in ("", None, "ChromIQ's reading program has stopped"):
        assert refusals.kind(unknown) == refusals.DOUBT


@pytest.mark.parametrize("text", list(GIVEN))
def test_the_ways_a_reason_is_passed_on_are_still_used(text):
    used = {ast.unparse(c.args[0]) for c in _calls(job, "_RowFailed", "_PatchFailed")}
    assert text in used


def test_the_reading_program_is_asked_the_same_way():
    """(reader.dual_compute: a program that stopped answers with its own words: "doubt")"""
    assert '"why": str(exc)' in Path(reader.__file__).read_text(encoding="utf-8")
