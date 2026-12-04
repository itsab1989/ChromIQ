"""Chart fixtures for the i1iSis drive tests: a ChromIQ i1iSis layout (the
side file) and a minimal ``.ti2`` with the same names, without Argyll."""
from __future__ import annotations

from pathlib import Path


def side_for(N=1008, paper=(210, 297), model="xl", pw=6, ph=6):
    from workflow.isis import chart as C
    kw = {"patch_w": pw, "patch_h": ph, C.MODEL_KEY: model}
    _o, g, s = C.layout_for(N, paper[0], paper[1], kw)
    return C.side_doc(s, paper=f"{paper[0]}x{paper[1]}", name="t",
                      title="t")


def write_ti2(path: Path, side: dict) -> Path:
    from workflow.isis.chart import placement_order
    locs = placement_order(None, side)
    rows = []
    for i, loc in enumerate(locs):
        v = (i * 7) % 101
        rows.append(f"{i + 1} {loc} {v:.2f} {100 - v:.2f} {(v * 3) % 101:.2f}")
    text = "\n".join([
        "CTI2", "", 'DESCRIPTOR "test chart"', 'ORIGINATOR "test"',
        'KEYWORD "CHROMIQ_ISIS_LAYOUT"', 'CHROMIQ_ISIS_LAYOUT "1"',
        'COLOR_REP "RGB"', "", "NUMBER_OF_FIELDS 5", "BEGIN_DATA_FORMAT",
        "SAMPLE_ID SAMPLE_LOC RGB_R RGB_G RGB_B", "END_DATA_FORMAT", "",
        f"NUMBER_OF_SETS {len(rows)}", "BEGIN_DATA", *rows, "END_DATA", ""])
    path.write_text(text, encoding="utf-8")
    return path
