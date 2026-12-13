"""ChromIQ charts made for the tests: targen, then ChromIQ's own layout
engine, then the scanner window's ``.cht``, exactly as Create Chart makes
them (the channels.json sidecar is written the way
`ChartCreator._embed_layout_geometry` writes it)."""
from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from tests.argyll_env import argyll_tool

from .printer import Printer
from .spectra import WL, xyz_d50

DPI = 150


@dataclass
class Chart:
    folder: Path
    stem: str
    kind: str

    @property
    def base(self) -> Path:
        return self.folder / self.stem

    @property
    def ti2(self) -> Path:
        return self.folder / f"{self.stem}.ti2"

    @property
    def ti3(self) -> Path:
        return self.folder / f"{self.stem}.ti3"

    @property
    def channels(self) -> Path:
        return self.folder / f"{self.stem}.channels.json"

    def tifs(self) -> "list[Path]":
        one = self.folder / f"{self.stem}.tif"
        if one.is_file():
            return [one]
        return sorted(self.folder.glob(f"{self.stem}_[0-9][0-9].tif"))

    def device(self) -> "tuple[list[str], np.ndarray]":
        """(SAMPLE_LOC ids, device values 0..1) from the .ti2."""
        from workflow.camera_printer.checks import read_device_values
        _k, ids, rows = read_device_values(self.ti2)
        return ids, np.array(rows, float) / 100.0


def make_chart(folder: Path, stem: str, patches: int, *, kind: str = "RGB",
               seed: int = 7, dpi: int = DPI) -> Chart:
    """targen (``-d2`` print RGB or ``-d4`` CMYK) and the layout engine
    (i1Pro, A4)."""
    from workflow.layout_engine.chart import build_chart
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    targen = argyll_tool("targen")
    d = "2" if kind == "RGB" else "4"
    subprocess.run([targen, "-v0", f"-d{d}", f"-f{patches}", stem],
                   cwd=folder, check=True, capture_output=True, timeout=300)
    res = build_chart(folder / f"{stem}.ti1", folder / stem, instrument="i1",
                      paper="A4", seed=seed, dpi=dpi)
    strips = folder / f"{stem}.strips.json"
    layout = json.loads(strips.read_text(encoding="utf-8"))
    layout.update(engine="chromiq", engine_version=1, seed=res.seed,
                  color_rep=res.color_rep)
    (folder / f"{stem}.channels.json").write_text(
        json.dumps({"layout": layout}), encoding="utf-8")
    return Chart(folder, stem, kind)


def write_measurement(chart: Chart, printer: Printer, out: "Path | None" = None,
                      *, verification: bool = False) -> Path:
    """What a spectrophotometer would write for the printed chart: the
    device values and the XYZ under D50 (perfect white Y = 100), with the
    spectra, as chartread writes them."""
    ids, dev = chart.device()
    refl = printer(dev)
    xyz = xyz_d50(refl)
    dev_names = (["RGB_R", "RGB_G", "RGB_B"] if chart.kind == "RGB"
                 else ["CMYK_C", "CMYK_M", "CMYK_Y", "CMYK_K"])
    spec = [f"SPEC_{int(w)}" for w in WL]
    fields = ["SAMPLE_ID", "SAMPLE_LOC"] + dev_names + \
        ["XYZ_X", "XYZ_Y", "XYZ_Z"] + spec
    head = ["CTI3", ""]
    if verification:
        head += ['KEYWORD "CHROMIQ_VERIFICATION"', 'CHROMIQ_VERIFICATION "true"', ""]
    head += ['DESCRIPTOR "Argyll Calibration Target chart information 3"',
             'ORIGINATOR "Argyll chartread"',
             'CREATED "Sun Dec 13 12:00:00 2026"',
             'DEVICE_CLASS "OUTPUT"',
             f'COLOR_REP "{"iRGB" if chart.kind == "RGB" else "CMYK"}_XYZ"',
             'TARGET_INSTRUMENT "X-Rite i1 Pro"',
             f'SPECTRAL_BANDS "{len(WL)}"',
             f'SPECTRAL_START_NM "{WL[0]:.6f}"',
             f'SPECTRAL_END_NM "{WL[-1]:.6f}"',
             f'SPECTRAL_NORM "{100.0:.6f}"', "",
             f"NUMBER_OF_FIELDS {len(fields)}", "BEGIN_DATA_FORMAT",
             " ".join(fields), "END_DATA_FORMAT", "",
             f"NUMBER_OF_SETS {len(ids)}", "BEGIN_DATA"]
    rows = []
    for k, (loc, d, x, r) in enumerate(zip(ids, dev, xyz, refl)):
        rows.append(" ".join([str(k + 1), f'"{loc}"']
                             + [f"{v * 100:.5f}" for v in d]
                             + [f"{v:.6f}" for v in x]
                             + [f"{v * 100:.6f}" for v in r]))
    out = out or chart.ti3
    out.write_text("\n".join(head + rows + ["END_DATA", ""]), encoding="utf-8")
    return out


def truth_by_loc(chart: Chart, printer: Printer) -> "dict[str, np.ndarray]":
    """The true XYZ (D50) of every patch, by plain SAMPLE_LOC."""
    from workflow.fall_off import plain_id
    ids, dev = chart.device()
    return {plain_id(i): x for i, x in zip(ids, xyz_d50(printer(dev)))}


def cht_and_cie(chart: Chart, ref: "Path | None" = None, work: "Path | None" = None):
    """The scanner window's .cht pages and .cie for this chart (ref: the
    measured .ti3, else the .ti2's aims)."""
    from workflow.scanin_target import build_scanin_target_from_paths
    work = work or chart.folder / "cache" / chart.stem
    work.parent.mkdir(parents=True, exist_ok=True)
    return build_scanin_target_from_paths(chart.channels, ref or chart.ti2, work)


def f_box_mm(cht: Path) -> "list[tuple[float, float]]":
    """The F line's four corners (TL, TR, BR, BL), millimetres on the page."""
    for line in Path(cht).read_text(encoding="utf-8").splitlines():
        t = line.split()
        if t and t[0] == "F":
            v = [float(x) for x in t[3:11]]
            return [(v[0], v[1]), (v[2], v[3]), (v[4], v[5]), (v[6], v[7])]
    raise ValueError(f"{cht} has no F line")
