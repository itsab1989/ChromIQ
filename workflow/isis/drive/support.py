# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""The Beta sub-option "Measure with the i1iSis from ChromIQ (first try)".

A sub-option of the Beta "X-Rite i1iSis charts" (`workflow.isis.support`):
it is read only while that Beta runs, at START, from the person's settings.
OFF (the default) CHANGES NOTHING: START on an i1iSis chart shows the
i1Profiler steps (M-ISIS-NOT-YET) exactly as before, and nothing that talks
to a device is imported: only this switch is read (the i1iSis Beta off:
not even this). Proved in a fresh process by
``tests/isis_drive/test_isis_drive_off_loads_nothing.py``.
"""
from __future__ import annotations

from typing import Any

#: the AppSettings key (``core.settings.DEFAULTS``: False)
SETTING = "isis_drive_beta"


def drive_enabled(settings: Any) -> bool:
    """True when START on an i1iSis chart drives the i1iSis: the i1iSis
    charts Beta runs AND its sub-option is ticked. Never raises."""
    from workflow.isis.support import isis_enabled
    if not isis_enabled():
        return False
    try:
        return bool(settings.get(SETTING, False))
    except Exception:  # noqa: BLE001 - a broken store means off
        return False
