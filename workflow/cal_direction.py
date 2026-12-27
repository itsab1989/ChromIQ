"""Which way round a printer calibration (.cal) is, and a copy that is right.

A ``.cal`` of printcal holds, among others, two tables that matter here:

* the first, the CURVES: what goes to the printer for each value asked for.
  They rise, from no ink to full ink or from black to white. Curves that fall
  print light as dark;
* the third, the EXPECTED RESPONSE: how far (ΔE) each value lies from the
  white paper. Re-calibrate and Verify aim at this table.

**THE FAULT THIS IS HERE FOR.** For Print RGB, printcal 3.5.0 writes the third
table of an Initial calibration from ink to white (printcal.c, "Compute
expected calibration adE76 curves", which has a case for ICX_ADDITIVE) and
reads it back that way (1081). Re-calibrate and Imitation target write it from
white to ink ("Copy out original expected calibration adE76 curves", no such
case). The next Re-calibrate from that file therefore aims at a printer that
runs backwards: it finishes without a word (exit 0), and its curves turn white
into black. Verify against such a file fails by 80 ΔE and more. CMYK and the
other ink sets have one direction only and are not touched by it.

Measured on 3.5.0 with made-up printers, in every ink set: with the third
table's rows put in the other order, that file IS the Initial file's table,
digit for digit, and the next Re-calibrate gives the same curves as from the
Initial file (difference 0.0). So ChromIQ hands printcal a corrected COPY. The
direction is read from the file itself, never guessed from its name or from
who wrote it; a file that cannot be told is refused.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

from core.text_io import read_text

#: COLOR_REP of the devices where 0 is full ink and 100 is white.
_ADDITIVE = {"RGB", "iRGB", "W", "iW"}

#: The least difference between the ends of a channel's response, in ΔE, that
#: says which end is the paper. Real inks give 30 and more.
_CLEAR_DE = 1.0

# `prev_state` answers
PREV_FINE = "fine"            # printcal reads it rightly as it is
PREV_TURN = "turn"            # printcal would read it backwards
PREV_NO_RESPONSE = "none"     # no third table: printcal 3.5.0 crashes on it
PREV_UNCLEAR = "unclear"      # cannot be told: do not use


@dataclass
class _Table:
    fields: "list[str]"
    rows: "list[list[str]]"
    lines: "list[int]"        # the line number of each row


def _tables(text: str) -> "tuple[list[str], list[_Table]]":
    lines = text.splitlines()
    out: "list[_Table]" = []
    fields: "list[str]" = []
    where = ""
    for i, line in enumerate(lines):
        s = line.strip()
        if s == "BEGIN_DATA_FORMAT":
            where, fields = "format", []
        elif s in ("END_DATA_FORMAT", "END_DATA"):
            where = ""
        elif s == "BEGIN_DATA":
            where = "data"
            out.append(_Table(fields, [], []))
        elif where == "format":
            fields.extend(s.split())
        elif where == "data" and s:
            out[-1].rows.append(s.split())
            out[-1].lines.append(i)
    return lines, out


def _numbers(t: _Table) -> "list[list[float]] | None":
    """The table as numbers, or None when it is not one."""
    try:
        rows = [[float(x) for x in r] for r in t.rows]
    except ValueError:
        return None
    if len(rows) < 2 or len(t.fields) < 2 or any(
            len(r) != len(t.fields) or not all(map(math.isfinite, r))
            for r in rows):
        return None
    return rows


def _color_rep(lines: "list[str]") -> str:
    for line in lines:
        if line.startswith("COLOR_REP"):
            return line.partition('"')[2].partition('"')[0].strip()
    return ""


def prev_state(path: "str | Path") -> str:
    """How printcal 3.5.0 would read *path* as the "previous" calibration.

    By the ORDER of the rows, because that is what printcal goes by: it does
    not look at the value in the first column."""
    lines, tables = _tables(read_text(Path(path), lenient=True))
    if len(tables) < 3 or not tables[2].fields or \
            not tables[2].fields[0].endswith("_I_DE"):
        return PREV_NO_RESPONSE
    rows = _numbers(tables[2])
    if rows is None:
        return PREV_UNCLEAR
    ink_first = set()
    for a, b in zip(rows[0][1:], rows[-1][1:]):
        if abs(a - b) >= _CLEAR_DE:
            ink_first.add(a > b)
    if len(ink_first) != 1:
        return PREV_UNCLEAR
    if _color_rep(lines) in _ADDITIVE:
        return PREV_FINE if ink_first == {True} else PREV_TURN
    # no known printcal writes an ink set this way round, so nothing says
    # what such a file means
    return PREV_FINE if ink_first == {False} else PREV_UNCLEAR


def write_turned_copy(src: "str | Path", dst: "str | Path") -> None:
    """*src* with the third table's response the other way round. Only the
    order of its values changes, not one digit; *src* is never written."""
    lines, tables = _tables(read_text(Path(src), lenient=True))
    t = tables[2]
    for n, line_no in enumerate(t.lines):
        lines[line_no] = " ".join([t.rows[n][0], *t.rows[-1 - n][1:]]) + " "
    Path(dst).write_text("\n".join(lines) + "\n", encoding="utf-8",
                         newline="\n")


def curves_are_spoiled(path: "str | Path") -> bool:
    """True when a channel of the calibration does not rise: it would print
    light as dark, or everything alike. True as well for a file without
    readable curves; an OSError is the caller's."""
    _lines, tables = _tables(read_text(Path(path), lenient=True))
    rows = _numbers(tables[0]) if tables else None
    if rows is None:
        return True
    rows.sort(key=lambda r: r[0])
    return any(b <= a for a, b in zip(rows[0][1:], rows[-1][1:]))


def curves_run_backwards(path: "str | Path") -> bool:
    """True only when the file's curves can be read and at least one runs the
    wrong way. For a .cal somebody wants to USE: a file that cannot be read
    here is left to the tool, whose own words then reach the user."""
    try:
        _lines, tables = _tables(read_text(Path(path), lenient=True))
    except OSError:
        return False
    rows = _numbers(tables[0]) if tables else None
    if rows is None:
        return False
    rows.sort(key=lambda r: r[0])
    return any(b < a for a, b in zip(rows[0][1:], rows[-1][1:]))


# ---------------------------------------------------------------------------
# What a person is told
# ---------------------------------------------------------------------------

def no_previous_text() -> str:
    """Re-calibrate or Verify with nothing under "Previous .cal file"."""
    from core.i18n import tr
    return tr(
        "This mode compares your new measurement with an earlier calibration, "
        "and the field “Previous .cal file” is still empty. Nothing was "
        "started and no file was changed.\n\n"
        "**What to do now:** click the folder button beside “Previous .cal "
        "file” and choose the calibration file of this printer and paper. In "
        "a ChromIQ project it is in the project's folder “cal” and its name "
        "ends in .cal. Then click the button again.\n\n"
        "**No calibration file yet?** Then set the mode to “Initial "
        "calibration”. It makes the first one.")


def previous_unusable_text(path: "str | Path") -> str:
    """The previous .cal does not say how the printer should behave."""
    from core.i18n import tr
    return tr(
        "ChromIQ cannot use this file as the previous calibration:\n{path}\n\n"
        "**Why:** Re-calibrate and Verify need to know how light or dark each "
        "ink should come out. A calibration file made by “Create Calibration "
        "File” holds a table with these values. In this file the table is "
        "missing, damaged or contradicts itself, and a new calibration made "
        "from it could swap light and dark. So nothing was started and no "
        "file was changed.\n\n"
        "**What to do now:** choose the file your “Initial calibration” made. "
        "In a ChromIQ project, earlier calibration files are kept in the "
        "project's folder “cal/old”. If you have no such file, set the mode "
        "to “Initial calibration” and make a new one. Build a new profile "
        "afterwards, because a new Initial calibration sets new goals."
    ).format(path=path)


def result_spoiled_text(state: "str | None") -> str:
    """printcal finished, but its new curves would spoil every print. *state*
    says what is on the disk now (one of the texts below)."""
    from core.i18n import tr
    text = tr(
        "ArgyllCMS finished, but ChromIQ checked the new calibration and it "
        "is wrong: at least one curve does not get stronger from light to "
        "dark. Every print made with it would have been spoiled, so ChromIQ "
        "does not use it.")
    if state:
        text += "\n\n" + state
    return text + "\n\n" + tr(
        "**The usual reason** is the measurement: the wrong chart was "
        "measured, the chart was printed with colour management switched on, "
        "or an ink was missing. It also happens when a goal of 0 % is set for "
        "an ink, or when the chart was made for Video RGB instead of Print "
        "RGB.\n\n"
        "**What to do now:** look at the printed calibration chart. Each ink "
        "should run evenly from light to dark. If it does not, print the "
        "chart again and measure it again. If it does, check that the "
        "measurement chosen above belongs to this chart, and that no ink has "
        "a goal of 0 %.")


def stopped_early_text() -> str:
    from core.i18n import tr
    return tr("ArgyllCMS stopped before the new calibration file was "
              "finished. The lines in the log above may say why.")


def no_file_text() -> str:
    from core.i18n import tr
    return tr("ChromIQ has deleted the unusable new file. There was no "
              "calibration file here before.")


def old_file_back_text(path: "str | Path") -> str:
    from core.i18n import tr
    return tr("Your earlier calibration file is still there, "
              "unchanged:\n{path}").format(path=path)


def old_file_is_a_copy_text(path: "str | Path", copy: "str | Path") -> str:
    from core.i18n import tr
    return tr(
        "**Your earlier calibration is safe, but not in its usual place.** "
        "ChromIQ could not put it back, because the disk is full or another "
        "program has the file open. Please do not use this file, if it is "
        "there:\n{path}\n\n"
        "Your earlier calibration is here:\n{copy}\n\n"
        "Close the other program or make some room on the disk. Then copy "
        "the earlier file over the first one.").format(path=path, copy=copy)


def bad_file_stays_text(path: "str | Path") -> str:
    from core.i18n import tr
    return tr(
        "ChromIQ could not delete the unusable new file, probably because "
        "another program has it open. Please do not use it, and delete it "
        "yourself:\n{path}").format(path=path)


def no_copy_text(path: "str | Path", folder: "str | Path",
                 reason: object) -> str:
    """The old .cal could not be copied, so printcal is not started."""
    from core.i18n import tr
    return tr(
        "Before a calibration file is replaced, ChromIQ keeps a copy of it. "
        "That copy could not be made, so nothing was started and your "
        "calibration file is unchanged:\n{path}\n\n"
        "**The reason:** {reason}\n\n"
        "**What to do now:** check that your disk is not full and that "
        "ChromIQ may write to this folder, then try again:\n{folder}"
    ).format(path=path, reason=reason, folder=folder)


def backwards_text(path: "str | Path") -> str:
    """A .cal about to be used in a chart or a profile runs backwards."""
    from core.i18n import tr
    return tr(
        "This calibration file runs the wrong way:\n{path}\n\n"
        "At least one of its curves turns light into dark, so every print "
        "made with it would be spoiled. Nothing was made with it, and the "
        "file was not changed.\n\n"
        "**How this happens:** ArgyllCMS 3.5.0 has a fault with Print RGB. "
        "When a printer was re-calibrated a second time, the new file could "
        "come out like this. ChromIQ now prevents it, but files made earlier "
        "stay as they are.\n\n"
        "**What to do now:** open Calibration & Profiling with Run type "
        "“Calibration”, choose “Re-calibrate” with this file as the “Previous "
        ".cal file”, and use the measurement of your last calibration chart. "
        "ChromIQ then makes a correct file. To go on without a calibration, "
        "leave this file out.").format(path=path)
