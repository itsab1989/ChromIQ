"""Which measurement a stopped and continued one carries on (4.3.139).

A measurement that is stopped, saved and continued later writes a report at
every stop, and each of those reports is dated by the file as it was then. So
one sheet read once looked like several measurements in the Measurement
Report. The report of the LATER state now records what it continues, under
``"continues"``::

    {"created": <the earlier report's stamp>, "ti3": <file name>,
     "patches": <read at that time>, "total": <patches on the chart>}

ONLY WHAT IS KNOWN IS RECORDED. The link is made from what the measuring
session itself saw: the file it was started on (:func:`state_at_start`) and
the file it left behind (:func:`link_at_end`). Without a link every state
stays a measurement of its own, which is what every report saved before this
is. Reading strips of a COMPLETE measurement again is not a continuation:
both states stay, before and after.
"""
from __future__ import annotations

import logging
from pathlib import Path

log = logging.getLogger("chromiq")

#: The report's key. Additive: an older ChromIQ ignores it.
CONTINUES_KEY = "continues"

#: Two readings are the same reading within this (XYZ, 0..100): the reader
#: writes the kept ones out again, rounded as before.
_SAME_XYZ = 0.02


def _readings(ti3: Path) -> dict:
    """``{patch name: (X, Y, Z)}`` of a measurement, {} when unreadable."""
    from workflow.ti3_analysis import parse_ti3
    data = parse_ti3(ti3)
    names = data.sample_locs or data.sample_ids
    return {str(n): tuple(float(v) for v in xyz)
            for n, xyz in zip(names, data.xyz)}


def state_at_start(ti3: "Path | str | None",
                   chart: "Path | str | None") -> "dict | None":
    """What a read that BUILDS ON *ti3* starts from, or None.

    None unless the file holds some, but not all, patches of a chart whose
    size is known. Never raises: a report's link is not worth a measurement.
    """
    from workflow.measurement_report import created_stamp_for
    from workflow.measurement_state import Ti3State, classify
    try:
        if ti3 is None or chart is None:
            return None
        ti3 = Path(ti3)
        facts = classify(ti3, chart)
        if facts.state is not Ti3State.PARTIAL or not facts.held \
                or not facts.expected or facts.held >= facts.expected:
            return None
        return {"created": created_stamp_for(ti3), "patches": int(facts.held),
                "total": int(facts.expected), "readings": _readings(ti3)}
    except Exception:      # noqa: BLE001
        log.debug("could not note what this read continues", exc_info=True)
        return None


def link_at_end(start: "dict | None", ti3: "Path | str",
                created: str) -> "dict | None":
    """The ``"continues"`` record for the report of *ti3*, or None.

    Only when the file holds MORE patches than at the start and still carries
    at least half of the readings it started with, unchanged. The second
    question keeps a file that merely took the first one's place (an import,
    a fresh read) from ever being called its continuation.
    """
    try:
        if not start or not start.get("created") \
                or str(start["created"]) == str(created):
            return None
        before, now = start.get("readings") or {}, _readings(Path(ti3))
        if not before or len(now) <= int(start["patches"]):
            return None
        kept = sum(1 for name, xyz in before.items()
                   if name in now and all(abs(a - b) <= _SAME_XYZ
                                          for a, b in zip(xyz, now[name])))
        if 2 * kept < len(before):
            return None
        return {"created": str(start["created"]), "ti3": Path(ti3).name,
                "patches": int(start["patches"]), "total": int(start["total"])}
    except Exception:      # noqa: BLE001
        log.debug("could not say what this measurement continues",
                  exc_info=True)
        return None


def continues(report: "dict | None") -> "dict | None":
    """The link a saved report carries, or None when it has none that can be
    read (a hand-edited or damaged one counts as none: the row is shown)."""
    link = (report or {}).get(CONTINUES_KEY)
    if not isinstance(link, dict):
        return None
    created, n, total = (link.get(k) for k in ("created", "patches", "total"))
    if not isinstance(created, str) or not created \
            or not isinstance(n, int) or not isinstance(total, int) \
            or isinstance(n, bool) or not 0 < n < total \
            or created >= str((report or {}).get("created") or ""):
        return None
    return link


def earlier_states(reports: "list[dict]") -> "dict[tuple, dict]":
    """``{(folder, created, file name): link}`` of every measurement that a
    later report in *reports* continues. The folder is ``_origin_dir``: one
    run's report never speaks about another run's measurement."""
    out: "dict[tuple, dict]" = {}
    for r in reports:
        link = continues(r)
        origin = str(r.get("_origin_dir") or "")
        if link is None or not origin:
            continue
        out[(origin, link["created"], str(r.get("ti3") or ""))] = link
    return out
