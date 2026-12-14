"""4.3.108: repeated patches cannot pull the camera reference's fit.

The frame for camera photos and the centre cross put 61 black and about 40
white patches on a chart. colprof fitted each as its own point and the
camera reference's black came out about 2 ΔE2000 too light (simulated,
on screen: Y 1.57 for 1.46); step 2 then measured every black that way.
Step 1 now averages the frame's and the cross's rows printed with the same
device values into one row before colprof (`values.average_repeated_patches`);
every other row, targen's usual repeats included, stays as it is.
"""
from __future__ import annotations

import inspect
from pathlib import Path

from workflow.camera_printer import values as V

#: every patch of these small charts counted as the frame's (the rule for
#: which rows may merge is tested on its own below)
EVERY = {f"A{i}" for i in range(1, 10)}

TI2_HEAD = """CTI2

DESCRIPTOR "Argyll Calibration Target chart information 2"
KEYWORD "SAMPLE_LOC"
NUMBER_OF_FIELDS 5
BEGIN_DATA_FORMAT
SAMPLE_ID SAMPLE_LOC RGB_R RGB_G RGB_B
END_DATA_FORMAT

NUMBER_OF_SETS {n}
BEGIN_DATA
"""

TI3_HEAD = """CTI3

DESCRIPTOR "Argyll Calibration Target chart information 3"
KEYWORD "CHROMIQ_RGB_GAIN"
CHROMIQ_RGB_GAIN "1.000000 1.000000 1.000000"
NUMBER_OF_FIELDS 7
BEGIN_DATA_FORMAT
SAMPLE_ID XYZ_X XYZ_Y XYZ_Z RGB_R RGB_G RGB_B
END_DATA_FORMAT

NUMBER_OF_SETS {n}
BEGIN_DATA
"""


def _files(tmp: Path, dev: "list[tuple]", meas: "list[tuple]"):
    ti2 = tmp / "c.ti2"
    rows = [f'{k + 1} "{loc}" {r} {g} {b}' for k, (loc, r, g, b) in enumerate(dev)]
    ti2.write_text(TI2_HEAD.format(n=len(rows)) + "\n".join(rows) + "\nEND_DATA\n",
                   encoding="utf-8")
    ti3 = tmp / "c.ti3"
    rows = [" ".join([loc] + [f"{v:.6f}" for v in vals]) for loc, *vals in meas]
    ti3.write_text(TI3_HEAD.format(n=len(rows)) + "\n".join(rows) + "\nEND_DATA\n",
                   encoding="utf-8")
    return ti2, ti3


def test_without_repeats_the_file_is_not_touched(tmp_path):
    ti2, ti3 = _files(tmp_path,
                      [("A1", 0, 0, 0), ("A2", 100, 100, 100), ("A3", 50, 20, 10)],
                      [("A01", 1.6, 1.5, 2.0, 1.9, 1.6, 2.7),
                       ("A02", 84, 87, 71, 85, 85, 85),
                       ("A03", 20, 15, 10, 30, 18, 12)])
    before = ti3.read_bytes()
    assert V.average_repeated_patches(ti3, ti2, EVERY) == 0
    assert ti3.read_bytes() == before


def test_repeats_become_one_averaged_row(tmp_path):
    ti2, ti3 = _files(tmp_path,
                      [("A1", 0, 0, 0), ("A2", 100, 100, 100), ("A3", 0, 0, 0),
                       ("A4", 50, 20, 10), ("A5", 0, 0, 0)],
                      [("A01", 1.0, 1.0, 1.0, 2.0, 2.0, 2.0),
                       ("A02", 84, 87, 71, 85, 85, 85),
                       ("A03", 2.0, 2.0, 2.0, 4.0, 4.0, 4.0),
                       ("A04", 20, 15, 10, 30, 18, 12),
                       ("A05", 3.0, 3.0, 3.0, 6.0, 6.0, 6.0)])
    assert V.average_repeated_patches(ti3, ti2, EVERY) == 2
    text = ti3.read_text(encoding="utf-8")
    assert "NUMBER_OF_SETS 3" in text
    assert 'CHROMIQ_RGB_GAIN "1.000000 1.000000 1.000000"' in text
    rows = text.split("BEGIN_DATA\n")[1].split("END_DATA")[0].split("\n")
    rows = [r.split() for r in rows if r.strip()]
    assert [r[0] for r in rows] == ["A01", "A02", "A04"]      # first id kept
    assert [float(v) for v in rows[0][1:]] == [2.0, 2.0, 2.0, 4.0, 4.0, 4.0]
    assert [float(v) for v in rows[1][1:]] == [84, 87, 71, 85, 85, 85]


def test_a_file_it_cannot_match_is_left_alone(tmp_path):
    ti2, ti3 = _files(tmp_path, [("A1", 0, 0, 0), ("A2", 0, 0, 0)],
                      [("A01", 1, 1, 1, 2, 2, 2), ("A02", 1, 1, 1, 2, 2, 2),
                       ("Z99", 1, 1, 1, 2, 2, 2)])
    before = ti3.read_bytes()
    assert V.average_repeated_patches(ti3, ti2, EVERY) == 0          # Z99 unknown
    assert ti3.read_bytes() == before
    assert V.average_repeated_patches(ti3, None, EVERY) == 0
    assert V.average_repeated_patches(ti3, tmp_path / "gone.ti2", EVERY) == 0
    assert ti3.read_bytes() == before


def test_an_id_twice_is_two_patches_and_nothing_is_merged(tmp_path):
    """Two pages whose ids start again: not the same patch."""
    ti2, ti3 = _files(tmp_path, [("A1", 0, 0, 0), ("A2", 0, 0, 0)],
                      [("A01", 1, 1, 1, 2, 2, 2), ("A02", 1, 1, 1, 2, 2, 2),
                       ("A01", 5, 5, 5, 9, 9, 9)])
    before = ti3.read_bytes()
    assert V.average_repeated_patches(ti3, ti2, EVERY) == 0
    assert ti3.read_bytes() == before


def test_a_failed_write_leaves_the_old_file(tmp_path, monkeypatch):
    ti2, ti3 = _files(tmp_path, [("A1", 0, 0, 0), ("A2", 0, 0, 0)],
                      [("A01", 1, 1, 1, 2, 2, 2), ("A02", 3, 3, 3, 4, 4, 4)])
    before = ti3.read_bytes()
    import os

    def refuse(*_a, **_k):
        raise OSError("disk full")
    monkeypatch.setattr(os, "replace", refuse)
    assert V.average_repeated_patches(ti3, ti2, EVERY) == 0
    assert ti3.read_bytes() == before
    assert not list(tmp_path.glob("*.averaging"))


def test_step_1_averages_after_balancing_and_the_dcp_keeps_every_row():
    from ui.dialogs import scanin_camera_printer as S
    src = inspect.getsource(S.CameraPrinterMixin._balance_camera_reference) \
        if hasattr(S, "CameraPrinterMixin") else inspect.getsource(S)
    i_unbal = src.index('b["unbalanced_text"] = Path(combined).read_bytes()')
    i_bal = src.index("V.balance_reference_ti3(combined)")
    i_avg = src.index("V.average_repeated_patches(combined")
    assert i_unbal < i_bal < i_avg
    from ui.dialogs import scanin_dialog as D
    assert "self._balance_camera_reference(combined, base)" in \
        inspect.getsource(D.ScannerProfileDialog._build_profile)


def test_the_record_counts_the_patches_as_printed():
    from ui.dialogs import scanin_camera_printer as S
    src = inspect.getsource(S)
    assert '"patches": len(ids) + int(b.get("averaged_rows") or 0)' in src
    # the warning about a small reference counts what the fit sees
    assert "K.few_patches(len(ids))" in src


def test_only_the_frame_and_cross_rows_merge(tmp_path):
    """A1 and A3 are frame blacks, A5 a black targen added: the frame's two
    become one row, targen's stays as it was, and so does every other row."""
    ti2, ti3 = _files(tmp_path,
                      [("A1", 0, 0, 0), ("A2", 100, 100, 100), ("A3", 0, 0, 0),
                       ("A4", 100, 100, 100), ("A5", 0, 0, 0)],
                      [("A01", 1.0, 1.0, 1.0, 2.0, 2.0, 2.0),
                       ("A02", 84, 87, 71, 85, 85, 85),
                       ("A03", 3.0, 3.0, 3.0, 4.0, 4.0, 4.0),
                       ("A04", 85, 88, 72, 86, 86, 86),
                       ("A05", 9.0, 9.0, 9.0, 9.0, 9.0, 9.0)])
    lines = ti3.read_text(encoding="utf-8").splitlines()
    assert V.average_repeated_patches(ti3, ti2, {"A1", "A3"}) == 1
    rows = ti3.read_text(encoding="utf-8").split("BEGIN_DATA\n")[1].split("END_DATA")[0]
    rows = [r for r in rows.split("\n") if r.strip()]
    assert [r.split()[0] for r in rows] == ["A01", "A02", "A04", "A05"]
    assert rows[0].split()[1:4] == ["2.000000"] * 3
    for kept in ("A02", "A04", "A05"):          # byte for byte
        assert next(l for l in lines if l.startswith(kept)) in rows


def test_a_chart_without_frame_or_cross_is_never_touched(tmp_path):
    ti2, ti3 = _files(tmp_path,
                      [("A1", 0, 0, 0), ("A2", 0, 0, 0)],
                      [("A01", 1.0, 1.0, 1.0, 2.0, 2.0, 2.0),
                       ("A02", 3.0, 3.0, 3.0, 4.0, 4.0, 4.0)])
    before = ti3.read_bytes()
    assert V.average_repeated_patches(ti3, ti2, set()) == 0
    assert V.average_repeated_patches(ti3, ti2, None) == 0
    assert ti3.read_bytes() == before


def test_the_frame_and_cross_patches_come_from_the_layout_never_a_colour():
    lay = {"edge_frame": {"mode": "greys", "patches": [
               {"loc": "A01", "colour": "black"}, {"loc": "B1", "colour": "white"},
               {"loc": "C1", "colour": "grey"}]},
           "centre_cross": {"patches": [{"loc": "K12", "colour": "white"}]}}
    assert V.frame_and_cross_ids(lay) == {"A1", "B1", "C1", "K12"}
    lay["edge_frame"]["mode"] = "marks"         # marks only: no patches
    assert V.frame_and_cross_ids(lay) == {"K12"}
    assert V.frame_and_cross_ids(None) == set()
    assert V.frame_and_cross_ids({}) == set()
    from ui.dialogs import scanin_camera_printer as S
    from ui.dialogs import scanin_dialog as D
    for src in (inspect.getsource(S.CameraPrinterMixin._balance_camera_reference),
                inspect.getsource(D.ScannerProfileDialog._average_repeats_for_colprof)):
        assert "self._frame_cross_ids()" in src
