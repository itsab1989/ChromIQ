"""NOTHING ON AN i1iO SHEET OVERLAPS UNLESS A PERSON ASKED FOR IT, AND THEN
IT IS SAID (the owner, watching the whole-workflow drive, 2026-11-13).

For a matrix of charts at values the panel offers without a warning (A4 and
Letter, crosses on and off, clip border on and off, underline on and off,
one and several pages), every printed element keeps at least 1 mm from every
other: the patches, the strip letters and their underline, the patch numbers,
the corner brackets, the clip border's content and the line
with the chart's name. And a chart offset that pushes the last strip, its
letter and the underline onto the name line is said, in the build's log and
under "Measured from Preview" alike.
"""
from __future__ import annotations

import itertools
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.test_i1io_letters_and_numbers_are_held_or_said import (  # noqa
    _build, i1io_on)

DPI = 100
CLEAR = 1.0 - 0.05          # 1 mm, less a twentieth for pixel rounding


def _apart(a, b, gap=CLEAR) -> bool:
    return (a[2] + gap <= b[0] or b[2] + gap <= a[0]
            or a[3] + gap <= b[1] or b[3] + gap <= a[1])


def _sheet(paper, crosses, clip, underline, n):
    from workflow.i1io import chart as C
    from workflow.layout_engine import geometry, instruments, papers
    kw = {"instrument": "IO2", "paper": paper, "dpi": DPI,
          C.AIM_MARKS_KEY: crosses, C.CLIP_KEY: clip,
          "underline_mode": "black" if underline else "off"}
    if clip:
        kw["clip_content_mode"] = "notes"
    fixed = C.fixed_build_kwargs(kw)
    geom = instruments.geom_from_build_kwargs(kw)
    w, h = (float(v) for v in papers.dimensions_mm(paper))
    layout = geometry.compute(geom, w, h, n)
    return C, kw, fixed, geom, layout, w, h


MATRIX = list(itertools.product(("A4", "Letter"), (True, False),
                                (True, False), (True, False), (528, 1200)))


@pytest.mark.parametrize("paper,crosses,clip,underline,n", MATRIX)
def test_every_element_keeps_1_mm_from_every_other(paper, crosses, clip,
                                                   underline, n):
    C, kw, fixed, geom, layout, w, h = _sheet(paper, crosses, clip,
                                              underline, n)
    labels = fixed[C.LABELS_KEY]
    # warning-free values: the checks say nothing
    assert C.furniture_warnings(geom, layout, w, h, DPI, labels,
                                crosses) == []
    band = C.clip_area(geom, w, h)
    content = None
    if band is not None:
        reach = float(getattr(geom, "clip_content_reach_mm", -1.0))
        content = (band[0], band[1], reach if reach >= 0 else band[2],
                   band[3])
    for page in range(layout.pages):
        cells = [c[3:] for c in C.page_patches(geom, layout, w, h, page)]
        letters = C.letter_boxes(geom, layout, w, h, page, DPI, labels)
        unders = [r for r, _rgb in C.underline_rects(geom, layout, w, h,
                                                     page, labels)]
        numbers = C._number_boxes(geom, layout, w, h, page, DPI, labels)
        zones = (C.bracket_rects_mm(geom, layout, w, h, page)
                 if C.on_page(crosses, page) else [])
        # the name line's paper: the band, as long as `text_room` lets it be
        # beside the brackets
        _col = C.text_column(w, h)
        _y0, _y1 = C.text_room(w, h, zones)
        line = [(_col[0], _y0, _col[2], _y1)] if zones else []
        groups = {"patches": cells, "letters": letters + unders,
                  "numbers": numbers, "brackets": zones, "name line": line,
                  "clip content": [content] if content else []}
        names = list(groups)
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                # a bracket hugs its corner of the patches (0.5 mm along the
                # strips, 1.0 across, less half its hairline); the clip
                # border's content and the numbers, and the name line and the
                # strips with their letters, keep 2 mm (the owner read 1 mm
                # as touching on the preview)
                pair = {a, b}
                gap = (0.4 if pair == {"brackets", "patches"}
                       else 2.0 - 0.05 if pair in (
                           {"clip content", "numbers"},
                           {"name line", "letters"},
                           {"name line", "patches"})
                       else CLEAR)
                for x in groups[a]:
                    for y in groups[b]:
                        assert _apart(x, y, gap), (page, a, x, b, y)


def test_a_chart_offset_never_reaches_the_name_line():
    """The drive's chart 3: chart offset X 2 and "Label offset" X 1 put the
    last strip, its letter and the underline on the logo, silently. The
    offset is fitted now (review 5, item 2): the right floor grows by it, so
    the strips end where they always did, 2 mm short of the line."""
    from workflow.i1io import chart as C
    from workflow.layout_engine import geometry, instruments, papers
    kw = {"instrument": "IO2", "paper": "Letter", "dpi": DPI,
          "offset_x": 2.0, "max_strip": 200.0, "nolimit": False,
          "strip_label_offset_x_mm": 1.0, "underline_mode": "black"}
    from workflow import measurement_messages as _mm
    _s, notes = C.preview_checks(dict(kw, area_target_count=900))
    # the numbers keep their "Clip" distance, and that is said (review 6)
    assert notes == [_mm._I1IO_NUMBERS_STAY]
    geom = instruments.geom_from_build_kwargs(kw)
    w, h = (float(v) for v in papers.dimensions_mm("Letter"))
    layout = geometry.compute(geom, w, h, 900)
    cells = [c[3:] for c in C.page_patches(geom, layout, w, h, 0)]
    col = C.text_column(w, h)
    assert max(c[2] for c in cells) <= col[0] - 2.0 + 1e-6


def test_a_name_line_with_no_paper_is_said(tmp_path, monkeypatch):
    """No aiming marks, a 5 mm right margin and a strip cap leave no paper beside
    the last strip: the line is left off, and that is said."""
    from workflow.i1io import chart as C
    # 4.3.57 (item 29): the seed's corners stay where they are; this set has a
    # pale one there, which would give the page its brackets (and its line
    # in the band): this test is about the page aimed at its corner patches
    monkeypatch.setattr(C, "visible", lambda rgb: True)
    result = _build(tmp_path, n=420, **{C.AIM_MARKS_KEY: False,
                                        C.CLIP_KEY: True,
                                        "clip_content_mode": "notes",
                                        "margins": (12.0, 5.0, 27.8, 32.0),
                                        "max_strip": 230.0, "nolimit": False,
                                        "edge_spacers": True,
                                        "spacer_mode": "bw"})
    assert any("is left off" in w and "name" in w for w in result.warnings)


OFFSETS = list(itertools.product(("A4", "Letter"), (True, False),
                                 ((3.0, 0.0), (-3.0, 0.0), (0.0, 3.0),
                                  (0.0, -3.0), (2.0, 2.0))))


@pytest.mark.parametrize("paper,crosses,offset", OFFSETS)
def test_a_chart_offset_keeps_every_clearance(paper, crosses, offset):
    """Review 6: the pairwise clearances hold with a chart offset too, the
    strip letters follow their strips along Y, and the patch numbers keep
    their rows (they keep their "Clip" distance across, which is said)."""
    from workflow import measurement_messages as _mm
    from workflow.i1io import chart as C
    from workflow.layout_engine import geometry, instruments, papers
    ox, oy = offset
    kw = {"instrument": "IO2", "paper": paper, "dpi": DPI,
          C.AIM_MARKS_KEY: crosses, "offset_x": ox, "offset_y": oy}
    fixed = C.fixed_build_kwargs(kw)
    geom = instruments.geom_from_build_kwargs(kw)
    w, h = (float(v) for v in papers.dimensions_mm(paper))
    layout = geometry.compute(geom, w, h, 528)
    labels = fixed[C.LABELS_KEY]
    said = C.furniture_warnings(geom, layout, w, h, DPI, labels, crosses)
    assert said == ([_mm._I1IO_NUMBERS_STAY] if ox else [])
    for page in range(layout.pages):
        cells = [c[3:] for c in C.page_patches(geom, layout, w, h, page)]
        letters = C.letter_boxes(geom, layout, w, h, page, DPI, labels)
        numbers = C._number_boxes(geom, layout, w, h, page, DPI, labels)
        zones = (C.bracket_rects_mm(geom, layout, w, h, page)
                 if C.on_page(crosses, page) else [])
        # the name line's paper: the band, as long as `text_room` lets it be
        # beside the brackets
        _col = C.text_column(w, h)
        _y0, _y1 = C.text_room(w, h, zones)
        line = [(_col[0], _y0, _col[2], _y1)] if zones else []
        groups = {"patches": cells, "letters": letters, "numbers": numbers,
                  "brackets": zones, "name line": line}
        names = list(groups)
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                pair = {a, b}
                gap = (0.4 if pair == {"brackets", "patches"}
                       else 2.0 - 0.05 if pair in ({"name line", "letters"},
                                                   {"name line", "patches"})
                       else CLEAR)
                for x in groups[a]:
                    for y in groups[b]:
                        assert _apart(x, y, gap), (page, a, x, b, y)
        # the letters sit past the strips' ends whatever the offset Y
        assert min(b[1] for b in letters) >= max(c[3] for c in cells)
        # every number on the row it names
        first = sorted((c for c in C.page_patches(geom, layout, w, h, page)
                        if c[1] == 0), key=lambda c: c[2])
        for n, c in zip(numbers, first):
            assert abs((n[1] + n[3]) / 2 - (c[4] + c[6]) / 2) < 0.05


def test_the_offset_x_note_gives_no_advice_that_moves_the_block():
    """4.3.34 review, minor: "change Clip by the same amount" also moved the
    patch block (A4, offset X 6, Clip 10 -> 16: first strip 28.5 -> 35.5 mm,
    504 -> 480 patches, gap unchanged). Only the true part is said, in every
    language."""
    import json
    from pathlib import Path
    from workflow import measurement_messages as _mm
    text = _mm._I1IO_NUMBERS_STAY
    assert text.endswith("They still name the right rows.")
    assert "same amount" not in text
    root = Path(__file__).resolve().parent.parent / "data" / "i18n"
    for f in sorted(root.glob("*.json")):
        if f.name.startswith("parameters"):
            continue
        cat = json.loads(f.read_text(encoding="utf-8"))
        if text in cat:
            assert cat[text].rstrip()[-1] in ".。", f.name
