"""ONLY THESE STRIPS, the safety review's words (2026-11-29, S-4 and N-1).

* The table's first page says which page (or piece) is laid when only some of the chart's pages
  are read, in place of "This chart has N pages; ChromIQ reads them one after the other", and
  the preview turns to that page.
* The Re-measurement Complete window says "your updated ICC profile" only when the run has a
  profile.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from ui.i1io_table_window import TableMeasureWindow
from workflow import measurement_messages as M

CORNER = "mark 1 at the top left"


def _win(read, page, pages=2, pieces=False):
    sheet = {"pages": [{} for _ in range(pages)]}
    if pieces:
        sheet["sheet"] = {}
    return SimpleNamespace(job=SimpleNamespace(pages_to_read=lambda: list(read), page=page - 1),
                           _sheet=sheet, _corner_text=lambda: CORNER)


def _body(page, pages, pieces=False):
    msg = M.M_I1IO_DRIVE_PREPARE_PIECES if pieces else M.M_I1IO_DRIVE_PREPARE
    return msg.render(page=page, pages=pages, corner=CORNER)[1]


def test_one_page_of_two_says_only_that_page():
    body = _body(2, 2)
    assert "ChromIQ reads them one after the other" in body
    out = TableMeasureWindow._prepare_body_for_the_pages_read(_win([2], 2), body, 2)
    assert "ChromIQ reads them one after the other" not in out
    assert ("Only page 2 of this chart's 2 pages has something to read this time, so you lay "
            "only page 2.") in out
    assert "Lay page 2 on the table" in out                       # the bullet stays
    assert out.count("\n\n") == body.count("\n\n")                # one paragraph for one


def test_some_pages_of_three_names_them():
    out = TableMeasureWindow._prepare_body_for_the_pages_read(_win([1, 3], 1, pages=3),
                                                              _body(1, 3), 3)
    assert "Pages 1 and 3 of this chart's 3 pages have something to read this time" in out
    assert "This chart has 3 pages" not in out


def test_pieces_say_which_piece_to_lay():
    out = TableMeasureWindow._prepare_body_for_the_pages_read(
        _win([2], 2, pieces=True), _body(2, 2, pieces=True), 2)
    assert "Only piece 2 of this chart's 2 pieces has something to read this time" in out
    assert "2/2" in out and "This chart has 2 pieces" not in out


@pytest.mark.parametrize("read,pages", [([1, 2], 2), ([1], 1)])
def test_every_page_read_keeps_the_words_as_they_were(read, pages):
    body = _body(1, pages)
    assert TableMeasureWindow._prepare_body_for_the_pages_read(
        _win(read, 1, pages=pages), body, pages) == body


def test_in_german_too(monkeypatch):
    import json
    from pathlib import Path
    import core.i18n as i18n
    root = Path(__file__).resolve().parents[2]
    cat = json.loads((root / "data/i18n/de.json").read_text(encoding="utf-8"))
    monkeypatch.setattr(i18n, "tr", lambda s: cat.get(s, s))
    monkeypatch.setattr(M, "tr", lambda s: cat.get(s, s))
    import ui.i1io_table_window as W
    monkeypatch.setattr(W, "tr", lambda s: cat.get(s, s))
    body = _body(2, 2)
    assert "nacheinander" in body
    out = TableMeasureWindow._prepare_body_for_the_pages_read(_win([2], 2), body, 2)
    assert "Nur Seite 2 der 2 Seiten dieses Charts" in out and "nacheinander" not in out


def test_the_preview_turns_to_the_first_page_read():
    from ui.tabs.tab_measure import TabMeasure
    shown = []
    fake = SimpleNamespace(_preview=SimpleNamespace(current_page=lambda: 0,
                                                    show_page=shown.append))
    sheet = {"pages": [{"strips": [{"patches": [{"loc": "A1"}]}]},
                       {"strips": [{"patches": [{"loc": "W1"}, {"loc": "W2"}]}]}]}
    TabMeasure._table_show_first_page_read(fake, sheet, {"W1", "W2"})
    assert shown == [1]
    TabMeasure._table_show_first_page_read(fake, sheet, {"A1", "W1"})
    assert shown == [1]                                           # page 1 shown already
    TabMeasure._table_show_first_page_read(fake, sheet, None)
    assert shown == [1]


def test_updated_profile_only_when_there_is_one():
    old = M.M_I1IO_DRIVE_REFINE_DONE_NEXT
    new = M.M_I1IO_DRIVE_REFINE_DONE_NEXT_NO_PROFILE
    kw = dict(build="Go", close="Close", tab="Build Profile", build_profile="Build Profile")
    assert "updated ICC profile" in old.render(**kw)[1]
    assert "updated" not in new.render(**kw)[1]
    assert "your ICC profile is made from these readings" in new.render(**kw)[1]
