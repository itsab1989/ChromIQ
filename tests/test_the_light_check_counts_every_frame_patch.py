"""The light check counts every frame patch, whatever the padding of the ids.

Found 2026-12-12 on the #223 guide pictures: an i1Pro A4 chart of 21 strips
of 25 patches has a greys frame of 88 patches (30 white, 29 black, 29 grey),
and the light check said "17 white" and "17 black". scanin writes the
SAMPLE_LOC of its .ti3 zero-padded ("A01"), the chart's frame record does
not ("A1"), and on the scanner and camera path only the locations with a
two-digit number paired.
"""
from workflow.layout_engine.edge_frame import ring
from workflow.scan_read_check import frame_evenness


def _letters(i: int) -> str:
    return chr(ord("A") + i)


def test_a_padded_ti3_still_counts_all_30_whites_29_blacks_29_greys():
    strips, steps = 21, 25
    cells = ring(strips, steps, greys=True)
    assert len(cells) == 88
    frame = [{"loc": f"{_letters(s)}{p + 1}", "page": 0, "colour": c}
             for s, p, c in cells]
    positions = {f"{_letters(s)}{p + 1}": (s * 10.0, p * 10.0)
                 for s in range(strips) for p in range(steps)}
    level = {"white": 92.0, "black": 8.0, "grey": 50.0}
    colour_of = {f["loc"]: f["colour"] for f in frame}
    # the device values as the .ti3 of a scanin read names them: padded
    device = {f"{_letters(s)}{p + 1:02d}": (level.get(
        colour_of.get(f"{_letters(s)}{p + 1}"), 40.0),) * 3
        for s in range(strips) for p in range(steps)}
    got = frame_evenness(frame, positions, device)
    assert got is not None
    assert (got.whites, got.blacks, got.greys) == (30, 29, 29)
