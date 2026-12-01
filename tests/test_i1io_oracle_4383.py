"""200 RANDOM OLD i1iO SAVES BUILD WHAT 4.3.83 BUILT (the i1iO redesign, 2026-12-01; the
challenge's S3a, the coordinator's oracle decision).

A seeded list of 200 recipes as 4.3.83 SAVED them (every paper the i1iO lays out on,
square and both honeycombs, clip border, aiming marks or none, offsets of both signs,
every patch-area alignment, typed margins above and below the floors, label options,
edge distances, helper-marker edges, spacers, patch sizes, sheets divided into pieces)
is built twice:

* by the FROZEN 4.3.83 build path (`tests/_i1io_oracle.py`), from 4.3.83's own saved
  recipe dict;
* by this tree, from that same dict LOADED the new way (converted into the landscape
  sheet's words, `page_frame.old_recipe_to_landscape`), SAVED, and LOADED again.

The side file and the `.ti2` must be identical (text, byte for byte, without the `.ti2`'s
clock), the page's capacity the same, a refusal the same refusal, and the TARGET LIST the
table works from (every aim point, every strip's run ends, every patch centre, in the
table's millimetres through `scan.sheet_table_mm`) the same list. Any one-step mirror, a
sign error that shows only with a non-zero offset, a non-centred alignment, Letter or
pieces, fails here.
"""
from __future__ import annotations

import json
import random
from pathlib import Path

import pytest

import _i1io_oracle as O
from workflow.layout_engine import page_frame as pf

N = 200
PAPERS = ("A4", "A4", "A4", "Letter", "Letter", "A3", "4x6", "203x254", "148x210",
          "60x297", "230x320")
ALIGNS = ("", "top-left", "top-center", "top-right", "center-left", "center",
          "center-right", "bottom-left", "bottom-center", "bottom-right")


def specs() -> "list[dict]":
    r = random.Random(4383)
    out = []
    for _ in range(N):
        f: dict = {}
        shape = r.random()
        if shape < 0.25:
            f["i1io_hex"] = True
        elif shape < 0.35:
            f.update(i1io_hex=True, i1io_hex_turned=False)
        if r.random() < 0.25:
            f.update(i1io_clip_border=True, clip_content_mode="notes")
        if r.random() < 0.2:
            f["i1io_crosses"] = False
        if r.random() < 0.5:
            f["offset_x_mm"] = round(r.uniform(-8, 8), 1)
            f["offset_y_mm"] = round(r.uniform(-8, 8), 1)
        f["i1io_align"] = r.choice(ALIGNS)
        if r.random() < 0.4:
            for e in ("top", "right", "bottom", "left"):
                f[f"margin_{e}"] = round(r.uniform(3, 32), 1)
        if r.random() < 0.5:
            f.update(label_style_explicit=True,
                     indicator_align=r.choice(["left", "center", "right"]),
                     strip_label_offset_mm=round(r.uniform(-4, 4), 1),
                     strip_label_offset_x_mm=round(r.uniform(-3, 3), 1))
        if r.random() < 0.3:
            f["text_edge_mm"] = r.choice([0.0, 2.0, 6.5, 9.0])
        if r.random() < 0.3:
            f["i1io_numbers_edge_mm"] = r.choice([0.0, 3.0, 7.5, 12.0])
        if r.random() < 0.2:
            f.update(helper_markers=True,
                     helper_markers_top_bottom=r.random() < 0.5,
                     helper_markers_sides=r.random() < 0.5)
        if r.random() < 0.2:
            f.update(show_strip_indicators=r.random() < 0.5,
                     show_row_indicators=r.random() < 0.5)
        if r.random() < 0.25:
            f["spacer_mode"] = r.choice(["none", "colored", "bw"])
            if f["spacer_mode"] == "none":
                f["spacer_on"] = False
        if r.random() < 0.25:
            f["patch_h_mm"] = r.choice([7.0, 8.9, 10.0, 12.0])
            f["patch_w_mm"] = r.choice([7.0, 8.0, 10.0])
        if r.random() < 0.15:
            f["edge_spacers"] = True
        if r.random() < 0.15:
            f["indicator_size_mm"] = r.choice([2.5, 4.0, 6.0])
        out.append({"paper": r.choice(PAPERS), "fields": f})
    return out


@pytest.fixture(scope="module")
def oracle(tmp_path_factory):
    assert O.archive_sha256() == O.ARCHIVE_SHA256, "the frozen 4.3.83 tree was changed"
    work = tmp_path_factory.mktemp("oracle4383")
    return O.run_oracle(specs(), work)


@pytest.fixture(autouse=True)
def _on():
    from workflow.i1io import support
    was = support.i1io_enabled()
    support.set_enabled_for_this_process(True)
    yield
    support.set_enabled_for_this_process(was)


def targets(side_text: "str | None") -> list:
    """The table's target list of a side file: per page, every aim point, every strip's
    run ends and every patch centre, in the table's millimetres (`scan.sheet_table_mm`)."""
    if side_text is None:
        return []
    from workflow.i1io.table.scan import sheet_table_mm
    sheet = json.loads(side_text)
    out = []
    for n, pg in enumerate(sheet["pages"]):
        for a in pg.get("aim_points") or []:
            out.append((n, "aim", a["number"], a.get("target"),
                        tuple(sheet_table_mm(sheet, a["page_mm"])), tuple(a["table_mm"])))
        for k, st in enumerate(pg.get("strips") or []):
            if "run_mm" in st:
                for end in st["run_mm"]:
                    out.append((n, "run", k, tuple(sheet_table_mm(sheet,
                                                                  (st["x_mm"], end)))))
            for q in st.get("patches") or []:
                out.append((n, "patch", q.get("loc"),
                            tuple(sheet_table_mm(sheet, q["centre_mm"]))))
    return out


def test_the_oracle_is_the_tagged_release():
    import tarfile
    with tarfile.open(O.ARCHIVE, "r:gz") as tar:
        names = set(tar.getnames())
    assert "workflow/layout_engine/geometry.py" in names
    assert "workflow/i1io/chart.py" in names
    assert not any(n.startswith("workflow/i1io/table/") for n in names)


def test_the_specs_cover_what_they_say():
    s = specs()
    assert len(s) == N
    seen = {k for sp in s for k in sp["fields"]}
    for k in ("i1io_hex", "i1io_clip_border", "i1io_crosses", "offset_x_mm", "margin_top",
              "strip_label_offset_mm", "text_edge_mm", "i1io_numbers_edge_mm",
              "helper_markers_sides", "spacer_mode", "patch_h_mm", "edge_spacers"):
        assert k in seen
    assert {sp["paper"] for sp in s} == set(PAPERS)
    assert {sp["fields"]["i1io_align"] for sp in s} == set(ALIGNS)


@pytest.mark.parametrize("i", range(N))
def test_an_old_save_builds_what_4383_built(oracle, i, tmp_path):
    from workflow.layout_engine.presets import LayoutRecipe
    res = oracle[i]
    saved = res["saved"]
    assert pf.FIELD_FRAME_KEY not in saved
    loaded = LayoutRecipe.from_dict(pf.old_recipe_to_landscape(saved))
    again = json.loads(json.dumps(loaded.to_dict()))
    assert again[pf.FIELD_FRAME_KEY] == pf.FIELD_FRAME_LANDSCAPE
    assert pf.RULES_KEY not in again
    got = O.build(LayoutRecipe.from_dict(again), tmp_path / "new")
    assert got["error"] == res["error"]
    assert got["count"] == res["count"]
    want = O.geometry_of(Path(res["folder"]))
    have = O.geometry_of(tmp_path / "new")
    if not res["error"]:
        assert want["chart.i1io.json"] is not None
    assert have["chart.i1io.json"] == want["chart.i1io.json"]
    assert have["chart.ti2"] == want["chart.ti2"]
    assert targets(have["chart.i1io.json"]) == targets(want["chart.i1io.json"])
