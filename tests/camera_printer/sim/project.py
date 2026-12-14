"""A ChromIQ project for the simulated end-to-end tests: run 1 holds the
reference chart and its spectrophotometer measurement, run 2 the chart to
be measured with the camera (printed, not measured)."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from . import chart as C
from . import render as R
from .printer import Printer


@dataclass
class Sim:
    root: Path
    name: str
    ref: C.Chart
    tgt: C.Chart

    def run(self, n: int) -> Path:
        return self.root / "runs" / f"run{n}"


def _meta(run_dir: Path, run_id: str, paper: str, uid: str) -> None:
    (run_dir / "meta.json").write_text(json.dumps(
        {"run_id": run_id, "paper": paper, "uid": uid,
         "instrument": "i1"}), encoding="utf-8")


def make_project(root: Path, printer: Printer, *, name: str = "CamProj",
                 ref_patches: int = 200, tgt_patches: int = 400,
                 tgt_kind: str = "RGB", paper1: str = "Premium Glossy",
                 paper2: "str | None" = None, ref_seed: int = 7,
                 tgt_seed: int = 11, tgt_printer: "Printer | None" = None
                 ) -> Sim:
    root = Path(root) / name
    runs = root / "runs"
    (root).mkdir(parents=True, exist_ok=True)
    (root / "project.json").write_text(json.dumps(
        {"schema_version": 3, "target_name": name, "current_run": "run2",
         "runs": ["run1", "run2"]}), encoding="utf-8")
    ref = C.make_chart(runs / "run1", name, ref_patches, seed=ref_seed)
    C.write_measurement(ref, printer)
    _meta(runs / "run1", "run1", paper1, "uid-run-1")
    tgt = C.make_chart(runs / "run2", name, tgt_patches, kind=tgt_kind,
                       seed=tgt_seed)
    _meta(runs / "run2", "run2", paper2 if paper2 is not None else paper1,
          "uid-run-2")
    return Sim(root, name, ref, tgt)


def photo(chart: C.Chart, printer: Printer, shot: R.Shot, out: Path, *,
          dng: bool = True, exif: "dict | None" = None,
          model: str = "Camera A", page: int = 0) -> "tuple[Path, list]":
    """The chart photographed (its page *page*, from 0): a Bayer DNG (or a
    linear TIFF) and the F box's corners in the decoded photo's pixels."""
    tif = chart.tifs()[page]
    img = (R.render(tif, printer, shot) if printer.kind == "RGB"
           else R.render_cmyk(tif, printer, shot))
    cht = C.cht_and_cie(chart, work=out.parent / "sim-cht" / chart.stem)
    corners = R.corners_px(C.f_box_mm(cht.cht_paths[page]), shot, C.DPI)
    out.parent.mkdir(parents=True, exist_ok=True)
    if dng:
        R.write_dng(out, img, model=model, exif=exif or {
            "exposure_s": 1 / 60, "f_number": 8, "iso": 100,
            "focal_mm": 100, "lens": "Sim 100mm Macro"})
    else:
        R.write_linear_tiff(out, img)
    return out, corners


def white_sheet(chart: C.Chart, printer: Printer, shot: R.Shot, out: Path,
                *, exif: "dict | None" = None, model: str = "Camera A"
                ) -> Path:
    from PIL import Image
    w, h = Image.open(chart.tifs()[0]).size
    shape = ((h + 2 * shot.margin) * shot.scale,
             (w + 2 * shot.margin) * shot.scale)
    img = R.white_sheet(shape, printer, shot)
    return R.write_dng(out, img, model=model, exif=exif or {
        "exposure_s": 1 / 60, "f_number": 8, "iso": 100, "focal_mm": 100,
        "lens": "Sim 100mm Macro"})


def add_run(sim: Sim, n: int, printer: Printer, *, patches: int = 300,
            kind: str = "RGB", paper: str = "Premium Glossy",
            seed: int = 23) -> C.Chart:
    """A further run with a printed (unmeasured) chart."""
    pj = sim.root / "project.json"
    data = json.loads(pj.read_text(encoding="utf-8"))
    data["runs"] = list(data["runs"]) + [f"run{n}"]
    pj.write_text(json.dumps(data), encoding="utf-8")
    ch = C.make_chart(sim.run(n), sim.name, patches, kind=kind, seed=seed)
    _meta(sim.run(n), f"run{n}", paper, f"uid-run-{n}")
    return ch


def set_paper(sim: Sim, n: int, paper: str) -> None:
    m = sim.run(n) / "meta.json"
    data = json.loads(m.read_text(encoding="utf-8"))
    data["paper"] = paper
    m.write_text(json.dumps(data), encoding="utf-8")
