"""Manual's layout panel beside a chart that was made in Guided.

Guided has no layout panel of its own, so until 4.3.132 a run made in Guided
stored whatever Manual's panel happened to hold, often another instrument's
layout, as if somebody had chosen it. These functions say what the chart itself
records and whether a stored panel can only be such a leftover. Pure: the tab
does the reading and the writing.

docs/design/per_target_settings.md §2.2 (the chart wins), §4c D-4 (a default is
not an answer).
"""
from __future__ import annotations

from dataclasses import fields, replace

#: Says who chose, or which shuffle: no part of the layout itself.
_NOT_THE_LAYOUT = frozenset({
    "seed", "seed_fixed", "layout_explicit", "label_style_explicit",
    "margins_explicit", "align_explicit", "auto_strip_mm"})
_MARGINS = ("margin_top", "margin_right", "margin_bottom", "margin_left")
_MARKS = ("layout_explicit", "label_style_explicit", "margins_explicit",
          "align_explicit")


def made_in_guided(layout) -> bool:
    """Whether a chart's recorded *layout* block says Guided made it."""
    return (isinstance(layout, dict)
            and layout.get("margins_chosen_by_user") is False
            and isinstance(layout.get("recipe"), dict))


def recipe_of_the_chart(layout, ti2=None):
    """The recipe of a Guided chart as the layout panel writes it once the
    chart is shown there (its own shuffle included), or None. *ti2*: the
    chart, whose own record says how an i1iO or i1iSis sheet was divided."""
    from workflow.layout_engine.presets import (LayoutRecipe, recipe_as_printed,
                                                recipe_types_are_right)
    if not made_in_guided(layout):
        return None
    try:
        printed = recipe_as_printed(layout)
    except (TypeError, ValueError, AttributeError, KeyError):
        return None                     # a damaged record
    if not recipe_types_are_right(printed):
        return None
    made = LayoutRecipe.from_stored(printed, ti2)
    on, seed = made.clip_content_mode, layout.get("seed")
    return replace(
        made, layout_explicit=True, area_ratio=made.area_ratio or 1.0,
        clip_content_when_on=made.clip_content_when_on
        or ("" if on == "off" else on),
        **({"seed": seed, "seed_fixed": True}
           if isinstance(seed, int) else {}))


def _style_fields() -> frozenset:
    from workflow.layout_engine.presets import LayoutRecipe
    return frozenset(f.name for f in fields(LayoutRecipe)
                     if f.name.startswith(("indicator_", "underline_")))


def same_layout(stored: dict, other: dict, *, by_itself: bool) -> bool:
    """Whether *stored* holds the layout *other*, every field that both know.

    *by_itself*: *other* is what the panel opens on, so "Use instrument
    margins" explains any margins, and a label style nobody chose is
    Preferences'."""
    skip = set(_NOT_THE_LAYOUT)
    if by_itself:
        if stored.get("use_instrument_margins"):
            skip.update((*_MARGINS, "use_instrument_margins"))
        skip.update(_style_fields())
    for key, value in stored.items():
        if key in skip or key not in other:
            continue
        want = other[key]
        if value == want or (not value and not want):
            continue
        if key == "area_ratio" and {value or 1.0, want or 1.0} == {1.0}:
            continue
        if key == "clip_content_when_on" and (
                not value or value == stored.get("clip_content_mode")
                or not want):
            continue
        return False
    return True


def never_chosen(stored, chart: dict, openings, other_charts) -> bool:
    """Whether the *stored* panel of a run WITHOUT THE MARK (saved by 4.3.131
    or older), whose Guided chart has the recipe *chart*, can only be a
    leftover: a layout for ANOTHER INSTRUMENT, and field for field what the
    panel opens on by itself, with no mark of a person's hand (*openings*), or
    the layout of another chart of the project (*other_charts*).

    On the chart's own instrument nothing is guessed: one number typed in
    Manual can make its layout equal to another chart's."""
    if (not isinstance(stored, dict)
            or stored.get("instrument") == chart.get("instrument")):
        return False
    if (not any(stored.get(m) for m in _MARKS)
            and any(same_layout(stored, o, by_itself=True)
                    for o in openings)):
        return True
    return any(same_layout(stored, o, by_itself=False) for o in other_charts)


#: The key in ``create_chart_ui`` that says whose Manual's panel is. 4.3.131
#: and older write that block anew without it, so a run they saved carries none.
MARK = "manual_panel"

#: The rows Manual takes from a Guided chart whose record holds what they said
#: before that, and nobody saw (`TabChart._transfer_guided_to_manual`).
ROWS_MANUAL_TAKES = ("printtarg-a", "printtarg-m", "printtarg-L",
                     "printtarg-P", "targen-c")


def mark_of(ui_state) -> "dict | None":
    """The mark of a stored ``create_chart_ui`` block, None without one."""
    mark = ui_state.get(MARK) if isinstance(ui_state, dict) else None
    return mark if isinstance(mark, dict) else None
