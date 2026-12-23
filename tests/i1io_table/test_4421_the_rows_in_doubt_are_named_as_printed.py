"""4.3.121 (second review, R1 to R4): the question at the ending about a page that looked read beside
its place twice names the row as the SHEET prints it, protects earlier readings, is announced in the
Measure tab's log, and no path to Save goes round it."""
from __future__ import annotations

from types import SimpleNamespace as NS

import pytest

from tests.i1io_table import bed_sim as B
from tests.i1io_table.test_window import open_window, settings  # noqa: F401 (the fixture)
from ui import i1io_table_window as W
from workflow import measurement_messages as M
from workflow.i1io.table import job as J
from workflow.layout_engine.labels import ChartLabels, labels_for_chart


def _named(sheet, page, row, strip_of=ChartLabels().strip_of):
    job = NS(_row_locs=lambda p, r: [q["loc"] for q in sheet["pages"][p]["strips"][r]["patches"]])
    win = NS(_sheet=sheet, _strip_of=strip_of, job=job)
    win._row_label = lambda p, r: W.TableMeasureWindow._row_label(win, p, r)
    return W.TableMeasureWindow._row_on_the_sheet(win, page, row)


@pytest.mark.parametrize("kw, said", [
    ({}, "row D"),
    ({"strip_pattern": "1-999", "patch_pattern": "A-Z, A-Z"}, "row 4"),
    # (the side file says only whether BOTH kinds of labels are printed: the counted name stays true)
    ({"row_indicators": False}, "row 4 (counted from the first row of the page)"),
    ({"draw_indicators": False}, "row 4 (counted from the first row of the page)"),
    ({"draw_indicators": False, "row_indicators": False},
     "row 4 (counted from the first row of the page)"),
], ids=["letters", "numbers", "letters_only", "no_letters", "none"])
def test_the_row_is_named_as_the_chart_prints_it(tmp_path, kw, said):
    chart = B.build_chart(tmp_path, count=125, i1io_hex=True, i1io_hex_turned=True, patch_w=10.0,
                          patch_h=10.0, i1io_limits=2, dpi=100, **kw)
    assert len(chart.sheet["pages"]) == 1
    assert _named(chart.sheet, 1, 4, labels_for_chart(chart.run.chart_ti2).strip_of) == said


def _sheet(pages, **more):
    strips = [{"patches": [{"loc": f"AB{n + 1}"} for n in range(3)]}]
    return dict({"pages": [{"strips": strips}] * pages}, **more)


def test_two_letters_a_page_a_piece_and_the_tabs_own_rule(monkeypatch):
    assert _named(_sheet(1), 1, 1) == "row AB"
    assert _named(_sheet(2), 2, 1) == "page 2, row AB"
    assert _named(_sheet(2, labels_printed=False), 2, 1) == \
        "page 2, row 1 (counted from the first row of the page)"
    assert _named(_sheet(1), 1, 1, strip_of=lambda loc: "Q" + loc[0]) == "row QA"
    assert _named(_sheet(1), 1, 1, strip_of=None).startswith("row 1 (counted")
    monkeypatch.setattr(W, "in_pieces", lambda _s: True)
    assert _named(_sheet(2), 2, 1) == "piece 2, row AB"


def test_the_message_has_one_colon_before_the_place():
    text = M.M_I1IO_DRIVE_ROWS_BESIDE_TWICE.render(row="page 2, row D")[1]
    assert text.startswith("Please look at your sheet from here on: page 2, row D. The colours")
    assert "whether the sheet had slipped during the rows read after this one" in text


# ---- the question itself ---------------------------------------------------------------------

@pytest.fixture
def at_the_end(qtbot, monkeypatch, tmp_path, settings):  # noqa: F811
    win, sim, run, p, saved, finished = open_window(qtbot, monkeypatch, tmp_path, settings,
                                                    asking=False)
    said, answers = [], []
    win.log_line.connect(said.append)
    p.drive_until("sheet_laid")
    monkeypatch.setattr(win, "answer", answers.append)
    win._strip_of = lambda loc: "ABCDEFGH"[int(loc.split("-")[0])]      # the fixture's own names

    def ask(doubt, earlier=False):
        asked = []
        doubts = [{"page": 1, "row": 2, "rows": [2, 3]}] if doubt else []
        monkeypatch.setattr(win.job, "rows_kept_in_doubt", lambda: doubts)
        monkeypatch.setattr(win, "_had_readings",
                            lambda rows: asked.append(rows) or (earlier and bool(rows)))
        win._ask_end(J.StepResult("end", J.Kind.NEEDS, "", confirm="end_of_session",
                                  detail={"end_state": {"read_in_this_session": 9}}))
        return asked
    return NS(win=win, p=p, said=said, answers=answers, ask=ask)


@pytest.mark.parametrize("doubt, earlier, filled", [
    (False, True, ["Save and stop"]), (True, False, ["Save and stop"]), (True, True, [])])
def test_save_is_not_the_highlighted_answer_over_earlier_readings(at_the_end, doubt, earlier,
                                                                 filled):
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest
    s = at_the_end
    asked = s.ask(doubt, earlier)
    text = s.win._text.text()
    assert ("from here on: row B." in text) is doubt
    assert (M.M_I1IO_DRIVE_ROWS_BESIDE_EARLIER.render()[1] in text) is (doubt and earlier)
    assert [b.text() for b in s.win._buttons] == ["Save and stop", "Discard and stop",
                                                  "Keep measuring"]
    assert [b.text() for b in s.win._buttons if b.isDefault()] == filled
    assert [b.text() for b in s.win._buttons if b.objectName() == "primary"] == filled
    if doubt:
        assert asked[-1] == [{"page": 1, "row": 2}, {"page": 1, "row": 3}]
    QTest.keyClick(s.win._popup, Qt.Key.Key_Return)
    assert s.answers == (["save"] if filled else [])


@pytest.mark.parametrize("doubt", [False, True])
def test_save_what_was_read_and_end_does_not_go_round_the_question(at_the_end, doubt):
    s = at_the_end
    s.win._save_at_ending = True
    s.ask(doubt)
    assert s.answers == ([] if doubt else ["save"]) and s.win._save_at_ending is False
    assert (s.win.pages_shown[-1] == "end_of_session") is doubt


def test_the_log_says_it_at_that_moment(at_the_end):
    s = at_the_end
    s.win._relay_progress({"event": "page_in_doubt", "page": 1, "row": 2})
    assert s.said[-1].startswith("Row B: from here on, the colours look once more")
    assert "goes on with the measurement" in s.said[-1]
