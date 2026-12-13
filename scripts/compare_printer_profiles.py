#!/usr/bin/env python3
"""Compare a printer profile with the one you trust, on a 9x9x9 RGB grid.

For the camera printer Beta's real-material test (DESIGN §4e): build one
profile from a chart measured with the spectrophotometer (the truth) and one
from the same chart measured with the camera, then

    python scripts/compare_printer_profiles.py camera.icc spectro.icc

prints two ΔE2000 figures (mean, 95th percentile, max):

* forward: what each profile says the printer prints for the same RGB;
* round trip: the colours the candidate profile asks for, printed as the
  trusted profile says the printer prints them, against what was meant.
  This is the error a print through the candidate profile would show.

Pass for the real-material test: round trip mean <= 1.0 and p95 <= 2.5.
A port of the study's ``camspec/accuracy.compare_printer_profiles``. Argyll's
xicclu comes from ``--argyll`` or ``CHROMIQ_ARGYLL_BIN`` or the app's default.
RGB printer profiles only.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from workflow.camera_printer.accuracy import de2000   # noqa: E402

GRID = np.array([(r, g, b) for r in np.linspace(0, 1, 9)
                 for g in np.linspace(0, 1, 9) for b in np.linspace(0, 1, 9)])


def _bin(arg: "str | None") -> Path:
    if arg:
        return Path(arg)
    if os.environ.get("CHROMIQ_ARGYLL_BIN"):
        return Path(os.environ["CHROMIQ_ARGYLL_BIN"])
    from core.platform_paths import default_argyll_bin_dir
    return Path(default_argyll_bin_dir())


def xicclu(bindir: Path, icc: Path, rows: np.ndarray, flags) -> np.ndarray:
    exe = bindir / ("xicclu.exe" if os.name == "nt" else "xicclu")
    text = "\n".join(" ".join(f"{v:.6f}" for v in r) for r in rows) + "\n"
    out = subprocess.run([str(exe), "-v0", *flags, str(icc)], input=text,
                         capture_output=True, text=True, encoding="utf-8",
                         check=True,
                         timeout=600).stdout
    return np.array([[float(x) for x in ln.split()]
                     for ln in out.strip().splitlines()])


def stats(d: np.ndarray) -> str:
    return (f"mean {d.mean():.2f}  p95 {np.percentile(d, 95):.2f}  "
            f"max {d.max():.2f}")


def compare(candidate: Path, trusted: Path, bindir: Path) -> "dict[str, np.ndarray]":
    target = xicclu(bindir, trusted, GRID, ["-ff", "-ir", "-pl"])
    fwd = xicclu(bindir, candidate, GRID, ["-ff", "-ir", "-pl"])
    dev = xicclu(bindir, candidate, target, ["-fb", "-ir", "-pl"])
    back = xicclu(bindir, trusted, dev, ["-ff", "-ir", "-pl"])
    return {"forward": de2000(fwd, target), "round trip": de2000(back, target)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("candidate", type=Path, help="the profile to check (.icc)")
    ap.add_argument("trusted", type=Path,
                    help="the profile you trust, from the spectrophotometer")
    ap.add_argument("--argyll", help="Argyll's bin folder")
    a = ap.parse_args(argv)
    res = compare(a.candidate, a.trusted, _bin(a.argyll))
    for name, d in res.items():
        print(f"{name:>10}: {stats(d)}  (ΔE2000, {len(d)} colours)")
    rt = res["round trip"]
    ok = rt.mean() <= 1.0 and np.percentile(rt, 95) <= 2.5
    print("PASS" if ok else "NOT within the real-material test's limits "
          "(round trip mean <= 1.0, p95 <= 2.5)")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
