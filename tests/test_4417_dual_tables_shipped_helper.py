"""4.3.117 (GitHub #226, approved by Basti 2026-12-19), end to end through the
SHIPPED helper: the tester's real factory tables, kA = -0 at 550 nm with kD > 0
there, go through the binary the app ships (``native/chromiq-chartread``) and
its replay instrument (the DUALCAL block's KA / KD lines, read by
chromiq_replay.c and handed to cq_dual_cal exactly as the instrument path
hands the EEPROM tables over).

``test_4417_dual_tables_ka_zero_band.py`` compiles chromiq_dualscan.c into a
small program of its own; this file proves that the helper itself, with
everything that feeds kA / kD into the calculation, does the same:

* the tables are accepted: the dual scan stays on, no ``dual_bad_uv_tables``;
* at 550 nm M2 == M0 and M1 != M0;
* M1 at 550 nm is ``L + s kD (U E - T / W E L)`` from the recorded values;
* the same recording with the 4.3.116 kind of fault (kD moved to 560 nm,
  outside 410-550 nm) is still refused, with ``dual_bad_uv_tables``.

Design: docs/design/i1pro2_dual_scan.md, section 24 (awaiting confirmation).
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent / "helpers"))
import replay_tools  # noqa: E402
from replay_tools import ReplaySession, parse_ti2_rows  # noqa: E402

from tests.test_4417_dual_tables_ka_zero_band import I550, KA_REAL, KD_REAL, S  # noqa: E402
from tests.test_i1pro2_dual_scan_engine import (  # noqa: E402
    _done, _dual_args, _paper, _spectra, _strip_of, _swipe, _vec)
from workflow.dual_scan import model  # noqa: E402
from workflow.i1pro3_conditions import data_block_hash  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SHIPPED = ROOT / "native" / ("chromiq-chartread.exe" if sys.platform == "win32"
                             else "chromiq-chartread")
WL = model.WAVELENGTHS

pytestmark = pytest.mark.skipif(not SHIPPED.exists(),
                                reason="the shipped chromiq-chartread is not in native/")


@pytest.fixture
def shipped(monkeypatch):
    """Launch the committed binary, whatever a build folder or
    $CHROMIQ_CHARTREAD says, as the i1Pro 2 replay instrument."""
    monkeypatch.setattr(replay_tools, "HELPER", SHIPPED)
    monkeypatch.setenv("CHROMIQ_REPLAY_INSTRUMENT", "i1pro2")
    return SHIPPED


def _cal():
    W = 0.9 + 0.02 * np.cos(WL / 50.0)
    T = 0.012 * np.exp(-(WL - 380) / 25.0) + 1e-4
    E = 2.4e4 * (1.0 + 0.3 * (WL - 380) / 350.0)
    return model.DualCalibration(W, T, E, 139, 139)


def _chart(tmp: Path, kd_line: str):
    """A real chart and a dual replay script with the tester's KA and the given
    KD line. Returns the chart base, the script, and per strip the L and U
    values exactly as the script holds them (parsed back from the text)."""
    from test_chartread_engine import _make_chart
    base = _make_chart(tmp, randomised=False)
    steps, rows = parse_ti2_rows(base.with_suffix(".ti2"))
    tab = model.UVTables.from_values(KA_REAL, KD_REAL)
    cal = _cal()
    rec = {}
    rp = tmp / "replay.txt"
    with rp.open("w", encoding="utf-8") as fp:
        fp.write(f"PATCHES {steps}\nDUALCAL\n")
        fp.write(f"W {_vec(cal.white)}\nT {_vec(cal.uv_tile)}\nE {_vec(cal.emis)}\n")
        fp.write(f"KA {_vec(KA_REAL)}\nKD {kd_line}\nCLOCKS 139 139\n")
        for k, letter in enumerate(sorted(rows)):
            m2, g = _paper([y for (_x, y, _z) in rows[letter]], k + 1)
            g = g / 25.0     # the real kA is ~20x the engine test's invented one:
            #                  keep the glow as small, so the strips read as their colours
            L, U, _m1 = model.forward(m2, g, cal, tab, S)
            fp.write(f"STRIP {letter}\n")
            ls, us = [], []
            for i in range(len(rows[letter])):
                a, b = _vec(L[i]), _vec(U[i])
                fp.write(f"LAMP {a}\nUV {b}\n")
                ls.append([float(v) for v in a.split()])
                us.append([float(v) for v in b.split()])
            rec[letter] = (np.array(ls), np.array(us))
    return base, rp, rec


def _recorded_cal(rp: Path):
    got = {}
    for ln in rp.read_text(encoding="utf-8").splitlines():
        key = ln.split(" ", 1)[0]
        if key in ("W", "T", "E") and key not in got:
            got[key] = np.array([float(v) for v in ln.split()[1:]])
    return got["W"], got["T"], got["E"]


def _measure(base, rp, cdir, two_strips=True):
    with ReplaySession(base, rp, extra_args=_dual_args(cdir, s=S)) as s:
        _swipe(s)
        if two_strips:
            _swipe(s, reversed=True)
        _done(s, unread=not two_strips)
    return [e for e in s.events if e.get("event") == "conditions"], s


def _percent(path: Path, nm: int) -> "dict[str, float]":
    """SPEC_<nm> of every patch as the file holds it (percent)."""
    text = path.read_text(encoding="latin-1")
    fields = text.split("BEGIN_DATA_FORMAT")[1].split("END_DATA_FORMAT")[0].split()
    data = text.split("\nBEGIN_DATA\n")[1].split("\nEND_DATA")[0]
    li, si = fields.index("SAMPLE_LOC"), fields.index(f"SPEC_{nm}")
    out = {}
    for ln in data.splitlines():
        t = ln.split()
        if len(t) == len(fields):
            out[t[li].strip('"')] = (float(t[si]), t[si])
    return out


def _last_digit(s: str) -> float:
    """Half a unit of the last printed digit of *s*: the file's rounding."""
    dec = len(s.split(".")[1]) if "." in s else 0
    return 0.5 * 10.0 ** (-dec)


def test_the_testers_tables_are_accepted_by_the_shipped_helper(tmp_path, shipped):
    base, rp, rec = _chart(tmp_path, _vec(KD_REAL))
    cdir = tmp_path / "conditions"
    cdir.mkdir()
    ev, s = _measure(base, rp, cdir)
    assert ev and all(e["active"] for e in ev), ev
    assert ev[0]["dual"] is True and ev[0]["extra"] == ["M1", "M2"], ev
    assert not any("bad_uv_tables" in line for line in s.raw_lines)

    h = data_block_hash(base.with_suffix(".ti3"))
    m0 = _percent(base.with_suffix(".ti3"), 550)
    m1 = _percent(cdir / f"{h}-M1.ti3", 550)
    m2 = _percent(cdir / f"{h}-M2.ti3", 550)
    assert len(m0) >= 20 and set(m1) == set(m0) == set(m2)
    W, T, E = _recorded_cal(rp)
    j = I550
    assert WL[j] == 550
    te = T[j] / W[j] * E[j]
    worst = 0.0
    glow = []
    for loc, (v0, s0) in m0.items():
        letter = _strip_of(loc)
        idx = int(loc[len(letter):]) - 1
        L, U = rec[letter][0][idx], rec[letter][1][idx]
        want = L[j] + S * KD_REAL[j] * (U[j] * E[j] - te * L[j])
        (v1, s1), (v2, s2) = m1[loc], m2[loc]
        # M0 is the lamp reading, M2 == M0 (J = 0 where kA = 0), each to the
        # last digit its file prints (M0 Argyll's %.7g, M1 / M2 six decimals)
        assert abs(v0 - 100 * L[j]) <= _last_digit(s0) + 1e-9, (loc, s0, L[j])
        assert abs(v2 - 100 * L[j]) <= _last_digit(s2) + 1e-9, (loc, s2, L[j])
        assert abs(v2 - v0) <= _last_digit(s0) + _last_digit(s2) + 1e-9, (loc, s0, s2)
        # M1 is the limit formula: the value the file holds is the formula's value
        # rounded to its last digit (0.5e-6 percent = 5e-9 in reflectance; the
        # helper's own double result is pinned to 1e-14 in
        # test_4417_dual_tables_ka_zero_band.py)
        d = abs(v1 - 100 * want)
        assert d <= _last_digit(s1) + 1e-9, (loc, s1, 100 * want)
        worst = max(worst, d)
        # and it is not M0: the daylight glow shows (M1 above M2 by more than
        # both roundings on every patch)
        assert v1 != v0, (loc, s0, s1)
        assert v1 - v2 > _last_digit(s1) + _last_digit(s2), (loc, s1, s2)
        glow.append(v1 - v2)
    assert worst <= 5.01e-7
    assert min(glow) > 0, "kD > 0 and a glowing paper: M1 above M2 at 550 nm"


def test_kd_moved_to_560_nm_is_still_refused(tmp_path, shipped):
    kd = list(KD_REAL[:I550]) + [0.0, KD_REAL[I550]]    # 19 values: kD at 560 nm
    base, rp, _rec = _chart(tmp_path, _vec(kd))
    cdir = tmp_path / "conditions"
    cdir.mkdir()
    ev, _s = _measure(base, rp, cdir, two_strips=False)
    lost = [e for e in ev if not e["active"]]
    assert lost and lost[0]["why"] == "dual_bad_uv_tables", ev
    assert list(cdir.iterdir()) == []
    assert _spectra(base.with_suffix(".ti3"))          # M0 measured as always
