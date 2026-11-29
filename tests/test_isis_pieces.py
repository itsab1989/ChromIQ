"""AN i1iSis CHART ON A SHEET ITS MODEL CANNOT TAKE IS CUT INTO PIECES
(`workflow.isis.pieces`, the owner's rulings of 25 Nov 2026).

The rule (a paper the model takes is one chart, any other is cut into
pieces, from paper and model only), the pinned table of the design, the
token, the doors in `layout_engine.papers`, and the build: every piece is a
page, the chart's record (side file schema 2, ``.ti2`` keyword, recipe
token) says the same division. The record and its one check are in
`test_isis_pieces_record.py`.
"""
from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

from workflow.isis import chart as C
from workflow.isis import pieces as P
from workflow.layout_engine import papers

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def isis_on():
    from workflow.isis import support
    was = support.isis_enabled()
    support.set_enabled_for_this_process(True)
    yield
    support.set_enabled_for_this_process(was)


#: The design's pinned table (coordinator's notes of design v2): patches on
#: one sheet, from the app's own layout code.
PINNED = [
    ("standard", "A3", 2, (210.0, 297.0), 2016),
    ("standard", "A2", 4, (210.0, 297.0), 4032),
    ("standard", "250x353", 1, (226.0, 353.0), 1350),            # B4
    ("standard", "304.8x457.2", 2, (226.0, 304.8), 2220),        # 12 x 18 in
    ("standard", "457.2x609.6", 4, (226.0, 304.8), 4440),        # 18 x 24 in
    ("standard", "431.8x558.8", 4, (215.9, 279.4), 3828),        # 17 x 22 in
    ("xl", "330.2x482.6", 1, (326.0, 482.6), 2961),              # 13 x 19 in
    ("xl", "A2", 2, (297.0, 420.0), 4704),
]


@pytest.mark.parametrize("model,paper,count,piece,patches", PINNED)
def test_the_pinned_table(model, paper, count, piece, patches):
    plan = P.rule_plan(papers.dimensions_mm(paper), model)
    assert plan is not None and plan.count == count
    assert plan.piece_mm == piece
    kw = {"instrument": "XRISIS", "paper": paper, "isis_model": model}
    assert C.capacity(kw) * count == patches
    assert papers.patches_on_a_sheet(C.capacity(kw), kw) == patches


@pytest.mark.parametrize("model,paper", [
    ("standard", "A4"), ("standard", "Letter"), ("standard", "Legal"),
    ("standard", "148x210"), ("standard", "203x254"),
    ("xl", "A3"), ("xl", "329x483"), ("xl", "11x17"), ("xl", "Legal")])
def test_a_paper_the_model_takes_is_one_chart(model, paper):
    sheet = papers.dimensions_mm(paper)
    assert P.fits_model(sheet, model)
    assert P.rule_plan(sheet, model) is None
    kw = {"instrument": "XRISIS", "paper": paper, "isis_model": model}
    assert papers.piece_mm_of(kw) == sheet
    assert not papers.is_divided(kw)


@pytest.mark.parametrize("model,paper,upright", [
    ("standard", "A4R", (210.0, 297.0)), ("standard", "LetterR",
                                          (215.9, 279.4)),
    ("xl", "420x297", (297.0, 420.0)), ("xl", "483x329", (329.0, 483.0))])
def test_a_landscape_code_of_a_paper_that_fits_is_one_chart_upright(
        model, paper, upright):
    kw = {"instrument": "XRISIS", "paper": paper, "isis_model": model}
    assert not papers.is_divided(kw)
    assert papers.piece_mm_of(kw) == upright
    assert C.page_of(kw) == (*upright, False)


def test_fitting_is_decided_by_paper_and_model_only():
    """Never by the margins or by whether the chart could be fed as printed:
    A4 with margins that make it a cut chart stays one chart."""
    kw = {"instrument": "XRISIS", "paper": "A4", "isis_model": "standard",
          "margins": (0.0, 0.0, 0.0, 0.0), "isis_header_mm": 80.0}
    assert not papers.is_divided(kw)
    assert P.plan_of(kw) is None


def test_fewer_patches_fewer_pieces_and_i1profilers_even_split():
    kw = {"instrument": "XRISIS", "paper": "A3", "isis_model": "standard"}
    o = C.options_from(kw)
    w, h, divided = C.page_of(kw)
    assert divided and o.piece_room == P.CUT_ROOM_MM
    assert C.grid_for(500, w, h, o).P == 1
    g = C.grid_for(1100, w, h, o)
    assert (g.C, g.R, g.P) == (28, 20, 2)
    assert papers.sheets_of(g.P, kw) == 1


def test_a_piece_counts_the_reach_less_by_the_white_beside_its_line():
    one = C.Options(model="standard")
    piece = C.Options(model="standard", piece_room=P.CUT_ROOM_MM)
    assert C.limits(one, 226.0, 353.0)[0] == 31
    assert C.limits(piece, 226.0, 353.0)[0] == 30
    # an A4 piece loses nothing by it
    assert C.limits(piece, 210.0, 297.0) == C.limits(one, 210.0, 297.0)


@pytest.mark.parametrize("model,paper", [(m, p) for m, p, *_ in PINNED]
                         + [("standard", "594x841"), ("xl", "594x841"),
                            ("standard", "210x900")])
def test_the_pieces_tile_the_sheet_and_read_in_order(model, paper):
    sheet = papers.dimensions_mm(paper)
    plan = P.rule_plan(sheet, model)
    cw, ch = plan.cell_mm
    for x, y in plan.places:
        assert x + cw <= sheet[0] + 0.01 and y + ch <= sheet[1] + 0.01
    assert len(set(plan.places)) == plan.count
    assert plan.piece_mm[0] <= P.WIDEST_MM[model]
    assert plan.piece_mm[1] <= P.LONGEST_MM[model]
    # read as a person holding the sheet with its pieces upright reads them
    if not plan.turn:
        assert list(plan.places) == sorted(plan.places,
                                           key=lambda p: (p[1], p[0]))
    else:
        assert list(plan.places) == sorted(plan.places,
                                           key=lambda p: (-p[0], p[1]))
    # the token names this plan, and only this one
    token = P.token_of(plan, model)
    assert token.startswith(f"isis1;{model};")
    assert P.from_token(token) == (model, plan)


@pytest.mark.parametrize("token", [
    "", "one", "not-trusted", "v1;sheet=297x420;piece=210x297;turn=1;at=0,0/0,"
    "210;cut_x=;cut_y=210",                                  # the i1iO's
    "isis1;standard;sheet=297x420;piece=210x297;turn=1;at=0,0;cut_x=;cut_y=210",
    "isis1;standard;sheet=297x420;piece=210x297;turn=1;at=0,0/0,210;cut_x=;"
    "cut_y=nan",
    "isis1;xx;sheet=297x420;piece=210x297;turn=1;at=0,0/0,210;cut_x=;cut_y=210",
    "isis1;standard;sheet=210x297;piece=210x297;turn=0;at=0,0;cut_x=;cut_y=",
    "isis1;standard;sheet=297x420;piece=240x297;turn=1;at=0,0/0,210;cut_x=;"
    "cut_y=210",
])
def test_a_token_that_is_not_ours_is_no_plan(token):
    assert P.from_token(token) is None


def test_a_stored_division_is_of_one_sheet_and_model():
    plan = P.rule_plan((297.0, 420.0), "standard")
    token = P.token_of(plan, "standard")
    assert P.plan_for((297.0, 420.0), "standard", token) == plan
    with pytest.raises(P.PieceRecordError):
        P.plan_for((420.0, 594.0), "standard", token)
    with pytest.raises(P.PieceRecordError):
        P.plan_for((297.0, 420.0), "xl", token)
    with pytest.raises(P.PieceRecordError):
        P.plan_for((297.0, 420.0), "standard", P.NOT_TRUSTED)
    assert P.plan_for((297.0, 420.0), "standard", P.ONE) is None


def test_with_the_beta_off_nothing_is_divided():
    from workflow.isis import support
    support.set_enabled_for_this_process(False)
    kw = {"instrument": "XRISIS", "paper": "A3", "isis_model": "standard"}
    assert papers.piece_mm_of(kw) == (297.0, 420.0)
    assert papers.patches_on_a_sheet(100, kw) == 100
    assert not papers.is_divided(kw)


def test_the_i1io_doors_are_its_own():
    """An i1iO recipe with i1iSis keys asks the i1iO's rule, never ours."""
    kw = {"instrument": "IO2", "paper": "A4", "isis_model": "xl",
          "isis_pieces": "isis1;garbage"}
    assert papers.piece_mm_of(kw) == papers.dimensions_mm("A4")


# ---- the build ------------------------------------------------------------

def _build(tmp_path, paper, n, model="", dpi=60, **kw):
    from tests._i1io_baseline import write_ti1
    from workflow.layout_engine import chart
    tmp_path.mkdir(parents=True, exist_ok=True)
    ti1 = write_ti1(tmp_path / "c.ti1", n)
    return chart.build_chart(ti1, tmp_path / "c", instrument="XRISIS",
                             paper=paper, isis_model=model, dpi=dpi, seed=7,
                             margins=(5.0, 5.0, 5.0, 5.0), patch_w=6.0,
                             patch_h=6.0, **kw)


def test_a_divided_chart_is_its_pieces(tmp_path):
    res = _build(tmp_path, "A3", 1100)
    side = json.loads((tmp_path / "c.isis.json").read_text(encoding="utf-8"))
    plan = P.rule_plan((297.0, 420.0), "standard")
    token = P.token_of(plan, "standard")
    assert res.isis_pieces == token
    assert side["schema"] == P.SCHEMA_PIECES
    assert side["paper"] == "A3" and side["paper_mm"] == [210.0, 297.0]
    assert side["sheet"]["token"] == token and side["sheet"]["pieces"] == 2
    assert (side["columns"], side["rows"], side["pages"]) == (28, 20, 2)
    assert [p["piece"]["place"] for p in side["pages_detail"]] == [1, 2]
    head = (tmp_path / "c.ti2").read_text(encoding="utf-8")
    assert f'{P.KEYWORD} "{token}"' in head
    assert len(res.tiff_paths) == 2
    assert P.record_of(tmp_path / "c.ti2") == ("standard", plan)
    from PIL import Image
    with Image.open(res.tiff_paths[0]) as im:      # a page is a piece
        assert abs(im.size[0] / im.size[1] - 210.0 / 297.0) < 0.01


def test_a_chart_on_a_paper_that_fits_carries_none_of_it(tmp_path):
    res = _build(tmp_path, "A4", 300)
    side = json.loads((tmp_path / "c.isis.json").read_text(encoding="utf-8"))
    assert res.isis_pieces == "" and side["schema"] == C.SCHEMA
    assert "sheet" not in side
    assert P.KEYWORD not in (tmp_path / "c.ti2").read_text(encoding="utf-8")
    assert P.record_of(tmp_path / "c.ti2") == ("standard", None)


def test_a_trimmed_sheet_is_one_piece(tmp_path):
    res = _build(tmp_path / "b4", "250x353", 1350)
    side = json.loads((tmp_path / "b4" / "c.isis.json").read_text(encoding="utf-8"))
    assert side["sheet"]["pieces"] == 1 and side["columns"] == 30
    assert side["sheet"]["cut_x_mm"] == [226.0]
    assert res.layout.pages == 1


def test_a_landscape_code_is_laid_out_upright(tmp_path):
    _build(tmp_path, "A4R", 300)
    side = json.loads((tmp_path / "c.isis.json").read_text(encoding="utf-8"))
    assert side["paper"] == "A4R" and side["paper_mm"] == [210.0, 297.0]
    assert side["fed_as_printed"] and "sheet" not in side


def test_a_page_typed_in_pixels_is_refused_with_its_own_words(tmp_path):
    from workflow.page_output import support as po
    was = po.page_output_enabled()
    po.set_enabled_for_this_process(True)
    try:
        with pytest.raises(C.IsisSheetRefused) as err:
            _build(tmp_path, "A3", 300, dpi=300, page_size={
                "w": [3508, "px"], "h": [4961, "px"], "ppi": 300})
        assert err.value.kind == "pixels"
        assert "pixels" in str(err.value) and "i1iSis" in str(err.value)
        # inches: the paper code holds the size, and it is divided
        res = _build(tmp_path / "in", "A3", 300, dpi=72, page_size={
            "w": [11.69, "in"], "h": [16.54, "in"], "ppi": 300})
        assert res.isis_pieces.startswith("isis1;")
    finally:
        po.set_enabled_for_this_process(was)


def test_a_record_that_cannot_be_trusted_is_refused_before_drawing(tmp_path):
    with pytest.raises(C.IsisSheetRefused) as err:
        _build(tmp_path, "A3", 300, isis_pieces=P.NOT_TRUSTED)
    assert err.value.kind == "record"
    assert not list(tmp_path.glob("c*.tif"))
    assert "change" not in str(err.value).split(".")[0].lower()


def test_no_divided_chart_says_feed_the_sheet_as_printed(tmp_path):
    _build(tmp_path, "A3", 300)
    side = json.loads((tmp_path / "c.isis.json").read_text(encoding="utf-8"))
    text = C.cut_instruction_of(side)
    assert "grey lines" in text and "as printed" not in text
    from workflow import measurement_messages as M
    note = M.M_ISIS_PRINT_NOTE.format(cut_or_not=text)
    assert "as printed" not in note
    assert "as printed" in C.cut_instruction_of({"fed_as_printed": True})


# ---- the readers -----------------------------------------------------------

def test_every_reader_inside_the_isis_modules_is_in_its_table():
    from tests.test_i1io_pieces import _calls
    want = json.loads((ROOT / "tests" / "data" / "isis_readers.json")
                      .read_text(encoding="utf-8"))["calls"]
    found: "dict[str, dict[str, int]]" = {}
    for f in sorted((ROOT / "workflow" / "isis").rglob("*.py")):
        rel = f.relative_to(ROOT).as_posix()
        for fn, name in _calls(f):
            d = found.setdefault(rel, {})
            d[f"{fn}: {name}"] = d.get(f"{fn}: {name}", 0) + 1
    assert found == {rel: {k: v["calls"] for k, v in d.items()}
                     for rel, d in want.items()}


def test_every_reader_of_the_i1io_table_says_what_it_is_for_the_isis():
    table = json.loads((ROOT / "tests" / "data" / "i1io_readers.json")
                       .read_text(encoding="utf-8"))["calls"]
    for rel, d in table.items():
        for k, v in d.items():
            assert v.get("XRISIS") in ("sheet", "piece", "count",
                                       "the rule itself",
                                       "not an i1iSis reader"), (rel, k)
            if v["is"] in ("piece", "count") and not rel.startswith(
                    "workflow/i1io/"):
                assert v["XRISIS"] == v["is"], (rel, k)
