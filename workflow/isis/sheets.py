"""THE PRINTED SHEETS OF AN i1iSis CHART IN PIECES (`workflow.isis.pieces`).

They are put together by the i1iO's composer (`workflow.i1io.sheets`, which
takes this Beta's record through its ``record`` keyword): the piece images
set on the sheet pixel for pixel, the thin grey cut lines where the plan
cuts, the places no piece takes left as plain paper, the files in
``exports/`` with their checksums, built again whenever they do not fit the
pages. Which composer's record a chart has is decided by what the CHART is
(its ``.ti2`` names the i1iSis, and the Beta is on), never by a side file
that happens to lie beside it.
"""
from __future__ import annotations

from pathlib import Path


def record_for(ti2):
    """The pieces module whose record the chart *ti2* is read by:
    `workflow.isis.pieces` for an i1iSis chart while its Beta is on, the
    i1iO's `workflow.i1io.pieces` for an i1iO chart while that Beta is on,
    else None (nothing of either is read)."""
    from .support import chart_names_isis, isis_enabled
    if isis_enabled() and chart_names_isis(ti2) is True:
        from . import pieces
        return pieces
    from workflow.i1io.support import chart_names_i1io, i1io_enabled
    if i1io_enabled() and chart_names_i1io(ti2) is True:
        from workflow.i1io import pieces
        return pieces
    return None


def sheet_keyword(ti2) -> dict:
    """The keyword to hand `workflow.i1io.sheets` for the chart *ti2*:
    ``{"record": ...}`` for an i1iSis chart, ``{}`` for the i1iO's."""
    from . import pieces
    return {"record": pieces} if record_for(ti2) is pieces else {}


def plan_of_chart(ti2):
    """The plan recorded with the chart of a printed sheet, whichever Beta
    made it (None: none, or a record that cannot be trusted)."""
    rec = record_for(ti2)
    if rec is None:
        return None
    try:
        got = rec.record_of(Path(ti2))
    except rec.PieceRecordError:
        return None
    if isinstance(got, tuple):
        return got[1]
    return got


def ensure(ti2) -> "list[Path]":
    """`workflow.i1io.sheets.ensure` for an i1iSis chart ([] for any other,
    and with the Beta off nothing is read)."""
    from . import pieces
    if record_for(ti2) is not pieces:
        return []
    from workflow.i1io import sheets
    return sheets.ensure(ti2, record=pieces)


def forget_of(ti2) -> None:
    from workflow.i1io import sheets
    sheets.forget_of(ti2)


def page_names_for(paths) -> "list[str]":
    """What the preview calls the printed sheets of an i1iSis chart in
    pieces ("Sheet 1 of 2"); [] for everything else (its pieces are its
    pages, "Page 1 / 4"). With the Beta off nothing is read. Never raises."""
    try:
        from .support import isis_enabled
        if not isis_enabled():
            return []
        from core.file_manager import sheet_of_chart
        from core.i18n import tr
        from . import pieces
        on = [sheet_of_chart(p) for p in paths or []]
        if not on or not all(on) or record_for(on[0][0]) is not pieces:
            return []
        from workflow.i1io import sheets
        si = sheets.info(on[0][0], record=pieces)
        total = si.sheets if si is not None else len(on)
        if not all(n <= total for _ti2, n in on):
            return []
        return [tr("Sheet {n} of {total}").format(n=n, total=total)
                for _ti2, n in on]
    except Exception:      # noqa: BLE001 - the preview's own words then
        return []
