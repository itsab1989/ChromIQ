"""F2 (2026-12-04, the first real i1iSis XL test): i1Profiler names an i1iSis
chart's columns A to Z and then 2A, 2B ... (its own preview of the tester's
28-column chart: corners A1 / 2B1 / A36 / 2B36). The printed strip letters
and cell names of a ChromIQ i1iSis chart now say the same, so the sheet and
i1Profiler's screen agree. A chosen strip pattern is kept as chosen."""
from __future__ import annotations

import pytest

from workflow.isis import chart as C
from workflow.layout_engine import permutation


@pytest.mark.parametrize("n,name", [(1, "A"), (26, "Z"), (27, "2A"),
                                    (28, "2B"), (52, "2Z"), (53, "3A")])
def test_the_column_names(n, name):
    assert C.isis_column_label(n) == name


def _sheet(N=1008):
    kw = {"patch_w": 6, "patch_h": 6, C.MODEL_KEY: "xl"}
    _o, g, s = C.layout_for(N, 210, 297, kw)
    return g, s


def test_the_testers_chart_has_i1profilers_corners():
    g, s = _sheet()
    assert (g.C, g.R) == (28, 36)
    side = C.side_doc(s, paper="210x297", name="t", title="t")
    corners = side["pages_detail"][0]["corners"]
    assert corners == {"top_left": "A1", "top_right": "2B1",
                       "bottom_left": "A36", "bottom_right": "2B36"}
    assert C.strip_name(s, 0, 26) == "2A"
    assert C.strip_name(s, 0, 25) == "Z"


def test_the_first_26_columns_are_unchanged():
    g, s = _sheet()
    for col in range(26):
        for row in (0, g.R - 1):
            slot = col * g.R + row
            assert C.cell_name(s, 0, col, row) == permutation.location_label(
                slot, g.R)


def test_a_chosen_strip_pattern_is_kept():
    g, s = _sheet()
    pats = ("A-Z, A-Z", permutation.DEFAULT_PATCH_PATTERN, permutation.ARGYLL)
    assert C.cell_name(s, 0, 26, 0, pats).startswith("2A")
    other = ("a-z, a-z", permutation.DEFAULT_PATCH_PATTERN,
             permutation.ARGYLL)
    assert C.cell_name(s, 0, 26, 0, other) == permutation.location_label(
        26 * g.R, g.R, *other)
