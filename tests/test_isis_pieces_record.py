"""THE DIVISION OF AN i1iSis CHART LIVES ONLY IN THE CHART'S OWN RECORD, AND
ONE CHECK HOLDS A STORED RECIPE AGAINST IT (`workflow.isis.pieces.judge`).

The record is the side file (schema 2, ``sheet`` block, every page's piece),
the ``.ti2`` keyword and the recipe kept with the chart (``channels.json``).
Presets, the defaults and the per-target settings never hold a division. A
chart is decided to be an i1iSis chart by its ``.ti2`` naming the i1iSis
(and the Beta), never by a side file lying beside it.
"""
from __future__ import annotations

import json
from dataclasses import replace

import pytest

from workflow.isis import pieces as P
from workflow.layout_engine import presets
from workflow.layout_engine.presets import LayoutRecipe, stored_recipe


@pytest.fixture(autouse=True)
def isis_on():
    from workflow.isis import support
    was = support.isis_enabled()
    support.set_enabled_for_this_process(True)
    yield
    support.set_enabled_for_this_process(was)


def _chart(tmp_path, paper="A3", n=1100, model=""):
    from tests.test_isis_pieces import _build
    res = _build(tmp_path, paper, n, model=model)
    return tmp_path / "c.ti2", res


def _side(ti2):
    return ti2.with_name("c.isis.json")


def test_a_chart_agrees_with_its_record(tmp_path):
    ti2, res = _chart(tmp_path)
    assert P.judge("", ti2, paper="A3", model="").token == res.isis_pieces
    assert P.judge(res.isis_pieces, ti2, paper="A3").token == res.isis_pieces


def test_a_recipe_that_contradicts_the_record_is_not_trusted(tmp_path):
    ti2, res = _chart(tmp_path)
    other = P.token_of(P.rule_plan((420.0, 594.0), "standard"), "standard")
    v = P.judge(other, ti2, paper="A3")
    assert P.is_not_trusted(v.token) and v.reason == "contradiction"
    assert P.is_not_trusted(P.judge(res.isis_pieces, ti2, paper="A3",
                                    model="xl").token)
    assert P.is_not_trusted(P.judge(res.isis_pieces, ti2, paper="A2").token)


@pytest.mark.parametrize("damage", ["side_gone", "keyword_gone",
                                    "token_changed", "schema_newer",
                                    "page_moved", "side_garbage",
                                    "paper_mm"])
def test_a_damaged_record_is_not_trusted(tmp_path, damage):
    ti2, res = _chart(tmp_path)
    side = _side(ti2)
    doc = json.loads(side.read_text(encoding="utf-8"))
    if damage == "side_gone":
        side.unlink()
    elif damage == "keyword_gone":
        ti2.write_text("\n".join(
            ln for ln in ti2.read_text(encoding="utf-8").splitlines()
            if not ln.startswith(P.KEYWORD)), encoding="utf-8")
    elif damage == "token_changed":
        doc["sheet"]["token"] = doc["sheet"]["token"].replace("cut_y=210",
                                                              "cut_y=211")
        side.write_text(json.dumps(doc), encoding="utf-8")
    elif damage == "schema_newer":
        doc["schema"] = 3
        side.write_text(json.dumps(doc), encoding="utf-8")
    elif damage == "page_moved":
        doc["pages_detail"][1]["piece"]["place"] = 1
        side.write_text(json.dumps(doc), encoding="utf-8")
    elif damage == "side_garbage":
        side.write_text("{not json", encoding="utf-8")
    elif damage == "paper_mm":
        doc["paper_mm"] = [297.0, 420.0]
        side.write_text(json.dumps(doc), encoding="utf-8")
    v = P.judge(res.isis_pieces, ti2, paper="A3")
    assert P.is_not_trusted(v.token) and not v.trusted
    assert (v.reason == "newer") == (damage == "schema_newer")
    with pytest.raises(P.PieceRecordError) as err:
        P.plan_for((297.0, 420.0), "standard", v.token)
    assert err.value.reason == v.reason


def test_an_earlier_versions_chart_on_a_paper_that_now_divides(tmp_path):
    """Made as ONE chart on A3 (as 4.3.69 did): its record has no division,
    and today's rule cuts A3 into pieces: refused, never redrawn whole."""
    ti2, _res = _chart(tmp_path, n=300)
    side = _side(ti2)
    doc = json.loads(side.read_text(encoding="utf-8"))
    doc["schema"] = 1
    doc.pop("sheet")
    doc["paper_mm"] = [297.0, 420.0]
    for p in doc["pages_detail"]:
        p.pop("piece")
    side.write_text(json.dumps(doc), encoding="utf-8")
    ti2.write_text("\n".join(
        ln for ln in ti2.read_text(encoding="utf-8").splitlines()
        if P.KEYWORD not in ln), encoding="utf-8")
    v = P.judge("", ti2, paper="A3")
    assert P.is_not_trusted(v.token) and v.reason == "earlier"
    assert "earlier version" in P.refusal_text(v.reason)


def test_an_earlier_landscape_chart_is_refused_and_a_fitting_one_kept(
        tmp_path):
    ti2, _ = _chart(tmp_path / "r", paper="A4R", n=300)
    doc = json.loads(_side(ti2).read_text(encoding="utf-8"))
    assert P.judge("", ti2, paper="A4R").token == P.ONE
    doc["paper_mm"] = [297.0, 210.0]             # as an earlier one laid it
    _side(ti2).write_text(json.dumps(doc), encoding="utf-8")
    assert P.judge("", ti2, paper="A4R").reason == "earlier"
    ti2, _ = _chart(tmp_path / "a4", paper="A4", n=300)
    assert P.judge("", ti2, paper="A4").token == P.ONE


def test_a_stale_side_file_beside_an_i1io_chart_changes_nothing(tmp_path):
    """The .ti2 names the i1iO: an .isis.json beside it is nobody's record."""
    ti2, _res = _chart(tmp_path)
    text = ti2.read_text(encoding="utf-8").replace("X-Rite i1iSis", "X-Rite i1iO")
    ti2.write_text(text, encoding="utf-8")
    assert P.record_of(ti2) is None
    assert P.judge("", ti2, paper="A3").token == P.ONE
    from workflow.i1io import sheets
    assert sheets.info(ti2) is None


def test_presets_and_defaults_never_hold_a_division(tmp_path):
    r = presets.default_recipe("XRISIS", "A3")
    r = replace(r, isis_pieces="isis1;standard;whatever")
    d = r.to_dict()
    assert "isis_pieces" not in d
    assert LayoutRecipe.from_dict({**d, "isis_pieces": "x"}).isis_pieces == ""
    assert "isis_pieces" not in __import__(
        "workflow.isis.support", fromlist=["x"]).CHART_RECIPE_KEYS


def test_the_record_kept_with_a_chart_holds_it_and_is_read_back(tmp_path):
    ti2, res = _chart(tmp_path)
    r = replace(presets.default_recipe("XRISIS", "A3"))
    d = stored_recipe(r, res)
    assert d["isis_pieces"] == res.isis_pieces
    back = LayoutRecipe.from_stored(d, ti2)
    assert back.isis_pieces == res.isis_pieces
    assert back.build_kwargs()["isis_pieces"] == res.isis_pieces
    # contradicted by the chart: not trusted, and the build refuses it
    other = P.token_of(P.rule_plan((420.0, 594.0), "standard"), "standard")
    assert P.is_not_trusted(LayoutRecipe.from_stored(
        {**d, "isis_pieces": other}, ti2).isis_pieces)


def test_with_the_beta_off_the_record_is_not_read(tmp_path):
    ti2, res = _chart(tmp_path)
    from workflow.isis import support
    support.set_enabled_for_this_process(False)
    d = stored_recipe(presets.default_recipe("XRISIS", "A3"), res)
    assert LayoutRecipe.from_stored(d, ti2).isis_pieces == ""
