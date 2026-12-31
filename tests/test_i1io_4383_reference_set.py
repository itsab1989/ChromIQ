"""THE i1iO CHARTS OF RELEASE 4.3.83, AS THE REDESIGN'S REFERENCE (step 0).

The i1iO chart is to be laid out on the standard layout; with default settings every chart
must stay what 4.3.83 makes, be shown as 4.3.83 shows it, and give the simulated table the
same targets. `scripts/i1io_reference_set.py` recorded that in the 4.3.83 tree
(``tests/data/i1io_4383_reference``): the matrix of the design (square and honeycomb, A4 and
Letter, clip border off and on, labels on and off, from Manual's panel), Guided, no aiming
marks, A3 in pieces, two pages, and the old-save sweep (every 4.3.65 baseline case and the
eleven honeycombs of `wip/i1io-geometry`). Per chart: the side file, ``.ti2``, strips and
channels files, every page's pixels, the preview's picture and every line the simulated
table is sent for page 1.

Here every case is built again in this tree and compared. Pixels and fonts are compared
only where Pillow / FreeType are the recorded ones, the preview only where Qt and the
platform plugin are too; a case that cannot be compared in full is SKIPPED with the reason,
never passed. On 4.3.83 itself every case is the same, which is what proves the tool.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "i1io_reference_set", ROOT / "scripts" / "i1io_reference_set.py")
R = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(R)

DOC = R.load()


@pytest.fixture(autouse=True)
def _i1io_on():
    from workflow.i1io import support
    before = support._latched
    support.set_enabled_for_this_process(True)
    try:
        yield
    finally:
        support._latched = before


def test_the_stored_cases_are_the_cases():
    assert set(DOC["cases"]) == set(R.all_cases())
    assert DOC["schema"] == R.SCHEMA
    # the design's matrix is all there: 16 charts plus the extras
    import re
    matrix = [n for n in R.main_cases()
              if re.fullmatch(r"m_(square|hex)_(A4|Letter)_(noclip|clip)_(labels|nolabels)", n)]
    assert len(matrix) == 16


def test_the_table_lines_kept_are_the_digests():
    import hashlib
    lines = R.load_bundle(R.DEFAULT_REF, "main_table_lines.json.gz")
    assert set(lines) == set(R.main_cases())
    for name, received in lines.items():
        t = DOC["cases"][name]["table"]
        assert len(received) == t["lines"]
        assert hashlib.sha256("\n".join(received).encode("utf-8")).hexdigest() == t["sha256"]


def test_the_gap_beside_the_sheet_is_the_only_thing_left_out(qapp):
    """The recorded previews are compared without the gap of 4.3.141 (`_preview`): a preview
    opens with exactly that gap, left and right only, and taking it away is all the tool does."""
    from ui.tiff_preview import TiffPreview
    pv = TiffPreview()
    try:
        assert pv._room == TiffPreview.AT_REST == (10, 0, 10, 0)
        pv.set_room(0, 0, 0, 0)
        m = pv._img_label.contentsMargins()
        assert (m.left(), m.top(), m.right(), m.bottom()) == TiffPreview.FRAME_LINE
    finally:
        pv.deleteLater()


def test_a_tenth_of_a_millimetre_is_seen(qapp):
    """The comparison can fail: one margin 0.1 mm larger moves the side file and the
    pages. (The table is sent the same lines: its targets are worked out from the three
    aims, which move with the sheet; the next test plants a target that moves.)"""
    def wider(kw):
        kw["margins"] = (kw["margins"][0] + 0.1,) + tuple(kw["margins"][1:])
        return kw
    diffs, _skipped = R.compare_case("m_square_A4_noclip_labels", doc=DOC, tweak=wider)
    said = "\n".join(diffs)
    assert "chart.i1io.json differs" in said
    assert "chart.tif pixels differ" in said


def test_a_moved_table_target_is_seen(qapp):
    """Patches 0.2 mm longer along the strip: the side file, the pages AND the lines sent
    to the table differ (every patch target after the first moves)."""
    def longer(kw):
        kw["patch_h"] = float(kw.get("patch_h") or 0) + 0.2
        return kw
    diffs, _skipped = R.compare_case("m_square_A4_noclip_labels", doc=DOC, tweak=longer)
    said = "\n".join(diffs)
    assert "table sha256 differs" in said, said


@pytest.mark.slow
@pytest.mark.parametrize("name", sorted(DOC["cases"]))
def test_the_chart_is_the_one_4383_made(name, qapp):
    diffs, skipped = R.compare_case(name, doc=DOC)
    assert diffs == []
    if skipped:
        pytest.skip("not compared in full here: " + "; ".join(skipped))


@pytest.mark.slow
@pytest.mark.parametrize("name", sorted(DOC["cases"]))
def test_the_landscape_chart_the_app_makes_is_4383_s_turned(name, qapp):
    """The i1iO redesign (step 4): the app hands an i1iO chart over as a landscape
    chart. Every page is the 4.3.83 page turned a quarter turn clockwise, pixel for
    pixel; the side file, the strips file and the channels file are 4.3.83's, the
    `.ti2` too plus ``CHROMIQ_I1IO_FRAME "landscape"``; the preview shows the very
    picture 4.3.83 showed; the simulated table is sent the same lines."""
    diffs, skipped = R.compare_case(name, doc=DOC, landscape=True)
    assert diffs == []
    if skipped:
        pytest.skip("not compared in full here: " + "; ".join(skipped))
