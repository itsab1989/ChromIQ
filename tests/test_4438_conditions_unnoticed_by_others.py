"""4.3.138: "Save M0, M1 and M2" for the i1Pro 3 is on for everybody, so the
owner of any other instrument must not notice it: no line in the log, no
folder, nothing in a preset, a default or a build record, no other window."""
from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from workflow import i1pro3_conditions as C                  # noqa: E402

#: the setting as a new user has it
ON = {C.SETTING: True}


class _S(dict):
    def get(self, k, d=None):
        return super().get(k, d)


def _ti3(path: Path, rows=((1, "A1", 50.0), (2, "A2", 20.0))) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "CTI3   \n\nDEVICE_CLASS \"OUTPUT\"\nCOLOR_REP \"iRGB_XYZ\"\n"
        "NUMBER_OF_FIELDS 8\nBEGIN_DATA_FORMAT\n"
        "SAMPLE_ID SAMPLE_LOC RGB_R RGB_G RGB_B XYZ_X XYZ_Y XYZ_Z\n"
        f"END_DATA_FORMAT\nNUMBER_OF_SETS {len(rows)}\nBEGIN_DATA\n"
        + "".join(f'{i} "{loc}" {v} {v} {v} {v} {v} {v}\n' for i, loc, v in rows)
        + "END_DATA\n", encoding="utf-8")
    return path


# ---- averaging --------------------------------------------------------------

def test_averaging_reads_without_m1_and_m2_says_nothing(tmp_path, monkeypatch):
    from ui.tabs.tab_measure import TabMeasure
    said = []
    tab = SimpleNamespace(_settings=_S(ON),
                          _log=SimpleNamespace(appendPlainText=said.append))
    monkeypatch.setattr(C, "average_conditions",
                        lambda *a, **k: said.append("averaged"))
    reads = [_ti3(tmp_path / f"runs/run1/reads/read{n}.ti3") for n in (1, 2)]
    out = _ti3(tmp_path / "runs/run1/P.ti3")
    TabMeasure._average_the_conditions(tab, out, reads, "mean")
    assert said == []
