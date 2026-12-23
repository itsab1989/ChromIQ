"""4.3.122: the i1iO table's pages, state line, countdown, notices and log lines name a row by the label
the sheet prints beside it ("Row D"), or by its number and what that counts where none is printed;
one row has its own words."""
from __future__ import annotations

import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.i1io_table.test_4420_every_way_a_row_is_refused import Fault
from tests.i1io_table.test_job_reading import small_sheet
from tests.i1io_table.test_window import open_window, project, settings  # noqa: F401
from ui import i1io_table_window as W
from workflow import measurement_messages as M
from workflow.i1io.table import job as J

I18N = Path(__file__).resolve().parents[2] / "data" / "i18n"
#: a row named by a bare number
BARE = re.compile(r"\brows? \d|\brows?[^.:]*: \d", re.IGNORECASE)
COUNTED = "(counted from the first row of the page)"


def letters(sheet):
    names = {str(q["loc"]): "ABCDEFGH"[n] for pg in sheet["pages"]
             for n, row in enumerate(pg["strips"]) for q in row["patches"]}
    return lambda loc: names.get(str(loc), "")


def _sitting(qtbot, monkeypatch, tmp_path, settings, args=None, **more):  # noqa: F811
    """A sitting whose third row is refused twice, up to that page; everything it says."""
    sheet = dict(small_sheet([4, 4, 4, 4]), **more)
    _proj, run = project(tmp_path, sheet)
    Fault(monkeypatch, "patch:reading_implausible", 2, 2, 0)
    said = []
    real = W.TableMeasureWindow._show
    monkeypatch.setattr(W.TableMeasureWindow, "_show", lambda win, page, title, body, *a, **k: (
        said.append((page, f"{title}. {body}")), real(win, page, title, body, *a, **k))[1])
    win, sim, run, p, saved, _f = open_window(qtbot, monkeypatch, tmp_path, settings, asking=False,
                                              sheet=sheet, run=run, args=args,
                                              strip_of=letters(sheet))
    win.log_line.connect(lambda t: said.append(("log", t)))
    win.notice.connect(lambda t: said.append(("notice", t)))
    assert p.drive_until("row_failed") == "row_failed"
    return SimpleNamespace(win=win, sim=sim, run=run, p=p, saved=saved, said=said)


def _to_the_end(s):
    s.win._stop_btn.click()
    s.p.press("Read it again")
    if s.p.page() == "go":
        s.p.press("Go")
    assert s.p.page() == "stopped_by_you"
    s.said.append(("text", s.win._text.text()))
    s.win._problem_btn.click()
    s.p.press("Cancel")
    s.win._end_btn.click()
    s.p.idle()
    s.said.append(("text", s.win._text.text()))
    s.p.press("Save and stop")
    s.p.idle()
    s.said.append(("text", s.win._text.text()))


@pytest.mark.parametrize("args", [None, ["-v", "-p"]], ids=["as set", "patch by patch"])
def test_a_whole_sitting_never_names_a_row_by_a_bare_number(qtbot, monkeypatch, tmp_path, settings,  # noqa: F811
                                                            args):
    s = _sitting(qtbot, monkeypatch, tmp_path, settings, args)
    page = s.win._text.text()
    assert "Row C of page 1 could not be read" in page and "not saved: A and B." in page
    _to_the_end(s)
    everything = "\n".join(t for _p, t in s.said)
    assert [t for _p, t in s.said if BARE.search(t)] == []
    assert "Reading row A on page 1 of 1" in everything or "row A" in everything
    for text in ("row A of page 1", "not confirmed yet: A and B.", "were not kept: A and B. Row C could"):
        assert text in everything, text


def test_without_printed_labels_the_number_says_what_it_counts(qtbot, monkeypatch, tmp_path,
                                                               settings):  # noqa: F811
    s = _sitting(qtbot, monkeypatch, tmp_path, settings, labels_printed=False)
    text = s.win._text.text()
    assert f"Row 3 {COUNTED} of page 1 could not be read" in text
    assert f"not saved: 1 and 2 {COUNTED}." in text
    assert "Reading row 1 of 4 on page 1 of 1..." in s.win._row_status(1)
    assert not re.search(r"\brow [A-D]\b", "\n".join(t for _p, t in s.said))


def test_the_app_log_says_once_which_names_the_numbers_have(qtbot, monkeypatch, tmp_path,
                                                            settings):  # noqa: F811
    import core.app_log as al
    got = []
    real = al.line
    monkeypatch.setattr(al, "line", lambda kind_, **k: (got.append((kind_, k)), real(kind_, **k))[1])
    _sitting(qtbot, monkeypatch, tmp_path, settings)
    assert [k for w, k in got if w == "table row names"] == [
        {"page": 1, "rows": 4, "first": "A", "last": "D"}]


# ---- the helpers -----------------------------------------------------------------------------
def test_lists_stay_readable():
    name = dict(enumerate("ABCDEFGH", 1)).get
    assert W.row_ranges([1, 2, 3, 5], name) == "A\u2013C and E"
    assert W.row_ranges([1, 2, 4], name) == "A, B and D"
    assert W.row_ranges([2, 1], name) == "A and B" and W.row_ranges([4], name) == "D"
    rows = [{"page": 1, "row": r} for r in (1, 2, 3)] + [{"page": 2, "row": 8}]
    assert W.rows_named(rows, 2, label=lambda _p, r: name(r)) == "page 1: A\u2013C; page 2: H"
    assert W.rows_named(rows, 2, True, lambda _p, r: name(r)) == "piece 1: A\u2013C; piece 2: H"
    assert W.rows_named(rows[:1], 1, True, lambda _p, _r: "") == \
        "1 (counted from the first row of the piece)"


@pytest.mark.parametrize("loc, strip", [("A7", "A"), ("AB12", "AB"), ("4A", "4"), ("12AB", "12"),
                                        ("7", "7"), ("x", "x")])
def test_the_strip_of_a_patch_on_lettered_and_on_numbered_rows(loc, strip):
    assert J._strip_of(loc) == strip


ONE_ROW = [m for m in M.CATALOGUE.values() if m.id.startswith("M-I1IO-DRIVE-") and m.count_key == "count"
           and "{rows}" in m.body or m.id == "M-I1IO-DRIVE-ROWS-NOT-JUDGED"]


def test_one_row_has_its_own_words():
    assert len(ONE_ROW) >= 17
    for m in ONE_ROW:
        kw = dict(rows="D", strips="D", row="E", where="w", log="l")
        one, more = m.render(count=1, **kw)[1], m.render(count=2, **kw)[1]
        assert "these rows" not in one and "these strips" not in one and "these other strips" not in one and one != more, m.id
        assert "this row" in one or "this strip" in one or "another strip" in one, m.id
        assert set(re.findall(r"{\w+}", m.body_one)) == set(re.findall(r"{\w+}", m.body)), m.id


def test_every_language_has_the_words_for_one_row_and_for_the_counted_name():
    keys = [m.body_one for m in ONE_ROW] + [
        "{row} (counted from the first row of the page)", "{rows} (counted from the first row of the page)",
        "{row} (counted from the first row of the piece)", "{rows} (counted from the first row of the piece)",
        "Reading row {row} on page {page} of {pages}...", "Reading row {row} on piece {page} of {pages}..."]
    for f in sorted(I18N.glob("*.json")):
        table = json.loads(f.read_text(encoding="utf-8"))
        for k in keys:
            assert table.get(k) and table[k] != k, (f.name, k[:60])
        for m in ONE_ROW if f.stem not in ("ja", "zh_CN") else ():        # (no plural there)
            assert table[m.body_one] != table[m.body], (f.name, m.id)
