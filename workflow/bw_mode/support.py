# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""THE SWITCH OF THE BLACK AND WHITE MODE BETA, AND THE MARK ON ITS CHARTS.

**The switch** (Preferences > Beta, off by default) is restart to apply, like
the other Betas: ``main()`` latches it before the window is built and
:func:`enabled` answers from that for the whole run.

**The mark** is ``LayoutRecipe.bw_mode``, stored with the chart in
``<name>.channels.json`` (layout > recipe) and only when it is on, so every
other chart's files are what they were. It goes wherever a chart goes: copied
runs, renamed projects, imported charts, the patch set editor.

IT COUNTS ONLY WHEN EVERY PATCH IS A GREY. The build drops it for any other
patch list (`workflow.layout_engine.chart.build_chart`), so a mark left on the
layout panel by a preset never reaches a colour chart, and a reader asks the
chart file again (:func:`is_bw_chart`), so a mark beside somebody else's
``.ti2`` means nothing either.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from core.logger import get_logger

log = get_logger(__name__)

#: The AppSettings key (``core.settings.DEFAULTS``: False).
SETTING = "bw_mode_beta"
#: "Don't show this again" in the window a black and white chart opens with.
HIDE_INFO_SETTING = "bw_mode_hide_chart_info"
#: The mark's name in a chart's stored recipe.
MARK = "bw_mode"

_latched: "bool | None" = None


def stored_value(settings: Any) -> bool:
    """What Preferences holds now (it may differ from the running value)."""
    try:
        return bool(settings.get(SETTING, False))
    except Exception:  # noqa: BLE001 - a broken store means "off"
        return False


def latch_from(settings: Any) -> bool:
    """Fix the running value from *settings*. Called once by ``main()``."""
    global _latched
    _latched = stored_value(settings)
    return _latched


def enabled() -> bool:
    """True when the Beta is on for THIS run of ChromIQ (read once)."""
    global _latched
    if _latched is None:
        try:
            from core.settings import AppSettings
            _latched = stored_value(AppSettings())
        except Exception:  # noqa: BLE001
            _latched = False
    return _latched


def set_enabled_for_this_process(value: "bool | None") -> None:
    """Tests and drivers only: set the running value (None = read again)."""
    global _latched
    _latched = None if value is None else bool(value)


def latched_value() -> "bool | None":
    """The running value as it is, without reading the store (tests use it
    to put things back as they found them)."""
    return _latched


# --------------------------------------------------------------- the mark
def all_grey(color_rep: str, device_rows) -> bool:
    """Whether every patch is a grey: an RGB list with red = green = blue in
    each row (*device_rows*: the device values). An empty list is not."""
    if str(color_rep) not in ("RGB", "iRGB"):
        return False
    rows = [tuple(float(v) for v in r) for r in device_rows]
    return bool(rows) and all(
        len(r) == 3 and max(r) - min(r) <= 0.005 for r in rows)


def ti1_is_grey(ti1: "Path | str") -> bool:
    """:func:`all_grey` of a patch list on disk."""
    from workflow.layout_engine.ti1_reader import read_ti1
    target = read_ti1(ti1)
    return all_grey(target.color_rep, (dev for dev, _xyz in target.patches))


def _chart_file_is_grey(ti2: Path) -> bool:
    from workflow.printer_calibration import device_fields_of, read_table
    fields, rows, kw = read_table(ti2)
    dev = device_fields_of(fields)
    if sorted(dev) != ["RGB_B", "RGB_G", "RGB_R"]:
        return False
    return all_grey(str(kw.get("COLOR_REP") or "iRGB"),
                    [[r[f] for f in dev] for r in rows.values()])


def is_bw_chart(ti2: "Path | str | None") -> bool:
    """Whether the chart *ti2* is one for the printer's black and white mode:
    its side file carries the mark and every patch of it is a grey. False
    without looking at any file while the Beta is off. Never raises."""
    if ti2 is None or not enabled():
        return False
    ti2 = Path(ti2)
    try:
        doc = json.loads(ti2.with_suffix(".channels.json").read_text(
            encoding="utf-8"))
        layout = doc.get("layout") if isinstance(doc, dict) else None
        recipe = layout.get("recipe") if isinstance(layout, dict) else None
        if not isinstance(recipe, dict) or recipe.get(MARK) is not True:
            return False
        return _chart_file_is_grey(ti2)
    except (OSError, ValueError, TypeError, IndexError, KeyError):
        log.debug("%s: no black and white mark could be read", ti2.name,
                  exc_info=True)
        return False


def srgb_profile() -> bytes:
    """The sRGB profile put into the pages of such a chart (one of ArgyllCMS's
    that ChromIQ ships): a picture program that finds no profile in a file may
    ask, or take its own working space."""
    from core.resource_path import resource_path
    return resource_path("assets/profiles/sRGB.icm").read_bytes()
