# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""4.3.122: WHAT BELONGS TO THE INSTRUMENT IN THE ARM, in one place. The table is one thing and the
instrument seated in it another: the table's code asks this description what the instrument is
and what it can do, so another one is an entry here and not an "if" in many places.

The numbers are those of ArgyllCMS (``native/instlib/i1pro_imp.c``) unless a line says otherwise;
where nobody has measured one, it says so."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Instrument:
    key: str
    #: the exact names ArgyllCMS gives it (``inst_name``)
    names: "tuple[str, ...]"
    #: as the session's log calls it
    label: str
    #: the colour standard it measures in when -A asks for none
    standard: str
    #: the stored white tile values of the table must be brought into the readings' standard
    #: first (calstd.py). An i1Pro 2 reads in the tile values' own standard, XRGA
    stored_white_needs_standard: bool
    #: seconds a patch takes, patch by patch, for "does the white last for this row"; None: the
    #: table's own estimate (spot.row_seconds)
    patch_s: "float | None"
    #: the lamp wait inside patch_s
    lamp_wait_s: float
    #: it reports its wavelength calibration, and a row is refused without one
    wavelength_check: bool
    #: M1 and M2 (a UV light)
    dual_scan: bool
    #: whole rows: the integration times (ms) it reads them with. A row is read in one movement
    #: only when the instrument reports one of these; () = the table's own recorded one (5.004)
    row_int_ms: "tuple[float, ...]"
    #: whole rows: only these speeds, in this order; None: as i1Profiler chose them (spot.py)
    row_speeds: "tuple[int, ...] | None"
    #: whole rows: readings asked for beyond the movement's own time (s): its first reading and
    #: the start of the movement after its lamp are not known
    row_extra_s: float
    #: whole rows with it were never recorded: tried one step at a time (job.py, "a row on trial")
    rows_on_trial: bool


I1PRO2 = Instrument(
    key="i1pro2", names=("X-Rite i1 Pro 2",), label="i1Pro 2", standard="XRGA",
    stored_white_needs_standard=False, patch_s=None, lamp_wait_s=0.0, wavelength_check=True,
    dual_scan=True, row_int_ms=(), row_speeds=None, row_extra_s=0.0, rows_on_trial=False)

#: Rev A to D (USB 0971:2000 like the i1Pro 2). Patch by patch: the driver's own steps are 1.85 s
#: (lamp off 1.5, dark, lamp on, reading) and the move about 0.4. Whole rows: 4.716 ms from
#: firmware 301 on, 8.84 ms before it (i1pro_imp.c, min_int_time). The slowest recorded speed
#: first: an unknown start of the movement then costs the fewest millimetres.
I1PRO = Instrument(
    key="i1pro", names=("GretagMacbeth i1 Pro", "Xrite i1 Pro", "X-Rite i1 Pro"), label="i1Pro",
    standard="GMDI", stored_white_needs_standard=True, patch_s=3.0, lamp_wait_s=1.5,
    wavelength_check=False, dual_scan=False, row_int_ms=(4.716, 8.84),
    row_speeds=(54, 61, 87, 88, 110, 118, 137, 138, 168), row_extra_s=0.4, rows_on_trial=True)

ALL = (I1PRO2, I1PRO)


def of_model(model) -> "Instrument | None":
    """The instrument *model* (ArgyllCMS's name) is, or None: another one, or no name. Exact names
    only."""
    return next((i for i in ALL if model in i.names), None)


def of_key(key) -> "Instrument | None":
    return next((i for i in ALL if i.key == key), None)


def row_int_ms(inst: Instrument, reported) -> "float | None":
    """The integration time (ms) *inst* reads whole rows with, from what it *reported* as its
    shortest; None: not one whole rows were prepared for."""
    try:
        r = float(reported)
    except (TypeError, ValueError):
        return None
    return next((v for v in inst.row_int_ms if abs(v - r) <= 0.005 * v), None)
