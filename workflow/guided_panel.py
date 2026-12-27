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


def recipe_of_the_chart(layout):
    """The recipe of a Guided chart as the layout panel writes it once the
    chart is shown there (its own shuffle included), or None."""
    from workflow.layout_engine.presets import (LayoutRecipe, recipe_as_printed,
                                                recipe_types_are_right)
    if not made_in_guided(layout) or not recipe_types_are_right(
            layout["recipe"]):
        return None
    made = LayoutRecipe.from_dict(recipe_as_printed(layout))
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
    """Whether the *stored* panel of a run whose Guided chart has the recipe
    *chart* can only be a leftover: field for field what the panel opens on by
    itself, with no mark of a person's hand (*openings*), or the layout of
    another chart of the project (*other_charts*)."""
    if not isinstance(stored, dict) or same_layout(
            stored, chart, by_itself=False):
        return False
    if (not any(stored.get(m) for m in _MARKS)
            and any(same_layout(stored, o, by_itself=True)
                    for o in openings)):
        return True
    return any(same_layout(stored, o, by_itself=False) for o in other_charts)


def rows_manual_took(recipe, own_dir) -> dict:
    """``{row key: test}``: the values Manual's rows take when it is opened on
    a Guided chart (`TabChart._transfer_guided_to_manual`). The chart's record
    holds what those rows said before that, and nobody saw them."""
    def _is(want):
        def test(v):
            try:
                return abs(float(v) - float(want)) < 1e-6
            except (TypeError, ValueError):
                return str(v) == str(want)
        return test

    def _own_file(v):
        from pathlib import Path
        # by its place in the project: the project may have been moved since
        return bool(v) and (Path(str(v)).parent.parts[-2:]
                            == Path(own_dir).parts[-2:])
    return {
        "printtarg-a": _is(round(float(recipe.pscale or 1.0), 3)),
        "printtarg-m": _is(int(recipe.border or 0)),
        "printtarg-L": lambda v: bool(v) is not bool(recipe.clip_border),
        "printtarg-P": lambda v: bool(v) is bool(recipe.nolimit),
        "targen-c": _own_file,
    }
