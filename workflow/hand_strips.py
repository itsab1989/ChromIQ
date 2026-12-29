"""Which measurements have reading-time bars under the chart: strips read BY HAND.

A bar says how long a person took over a strip, so it only helps where a person
moves the instrument (Basti, 2026-12-29). This is the one place that decides it;
the Measure tab asks here before it keeps a time, and for its round button.

No bars for:

* an instrument that moves by itself or reads a whole sheet: the i1iO table, the
  SpectroScan, the i1iSis, the FD-9 and the Barbieri Spectro 100xy (a chart made
  for the i1iO is read by hand like any other while the table option is off);
* the CR30, which is placed on one patch at a time;
* every instrument while it reads patch by patch, or the whole chart at once.

An instrument whose name ChromIQ does not know counts as a hand instrument.
Bars that are already there are not this module's business: strips read earlier in
the same measurement keep theirs when it goes on patch by patch.
"""
from __future__ import annotations


def reads_strips_by_hand(instrument: "str | None", *, patch_by_patch: bool = False,
                         whole_chart: bool = False) -> bool:
    """*instrument*: the name it reported, or the chart's ``TARGET_INSTRUMENT``."""
    if patch_by_patch or whole_chart:
        return False
    from core.measure_pace import model_key
    from workflow.barbieri.support import is_barbieri_instrument_name
    from workflow.fd9.support import is_fd9_instrument_name
    from workflow.i1io.support import i1io_enabled, is_i1io_instrument_name
    from workflow.isis.support import is_isis_instrument_name
    if i1io_enabled() and is_i1io_instrument_name(instrument):
        return False
    if any(names_it(instrument) for names_it in (
            is_isis_instrument_name, is_barbieri_instrument_name,
            is_fd9_instrument_name)):
        return False
    return model_key(instrument) not in ("spectroscan", "cr30")
