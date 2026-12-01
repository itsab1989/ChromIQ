"""Shared helpers of the i1iO landscape-frame tests (the i1iO redesign, 2026-12-01):
build an i1iO chart from a `LayoutRecipe` exactly as Create Chart's Manual does (the
recipe's build kwargs through `ChartCreator._engine_kwargs`, fixed patch set, seed and
date: `_i1io_baseline`), and read its geometry files back for comparison."""
from __future__ import annotations

from pathlib import Path

import _i1io_baseline as base

#: the geometry files compared byte for byte (the `.ti2` without its clock)
GEOMETRY = ("chart.i1io.json", "chart.ti2")


def build_recipe(recipe, out: Path, count="page", rep: str = "RGB",
                 dpi: int = base.DPI) -> Path:
    """Build *recipe* (a `LayoutRecipe` for the i1iO) into *out* (a new folder) and return
    the folder. *count* "page" is one full page (as the recipe lays it out)."""
    from dataclasses import replace

    from workflow.chart_creator import ChartParams
    from workflow.layout_engine import chart, geometry, instruments, papers
    out.mkdir(parents=True, exist_ok=True)
    recipe = replace(recipe, dpi=dpi, seed=base.SEED)
    params = ChartParams(instrument="IO2", paper=recipe.paper, is_manual=True,
                         tiff_dpi=dpi, layout_recipe=recipe,
                         chart_date=base.CHART_DATE, target_name="Proof")
    creator = base._creator()
    kw = creator._engine_kwargs(params)
    kw["seed"], kw["chart_date"] = base.SEED, base.CHART_DATE
    if count == "page":
        geom = instruments.geom_from_build_kwargs(kw)
        w, h = papers.dimensions_mm(kw["paper"])
        count = geometry.patches_per_sheet(geom, w, h)
    ti1 = base.write_ti1(out / "chart.ti1", int(count), rep)
    chart.build_chart(ti1, out / "chart", label_rule="argyll", **kw)
    return out


def geometry_bytes(folder: Path) -> "dict[str, bytes]":
    """The side file and the `.ti2` of the chart in *folder* (the `.ti2` without its
    CREATED line), as bytes."""
    out = {}
    for name in GEOMETRY:
        data = (folder / name).read_bytes().replace(b"\r\n", b"\n")
        if name.endswith(".ti2"):
            data = b"\n".join(ln for ln in data.split(b"\n")
                              if not ln.startswith(b"CREATED "))
        out[name] = data
    return out


def assert_same_geometry(a: Path, b: Path) -> None:
    ga, gb = geometry_bytes(a), geometry_bytes(b)
    for name in GEOMETRY:
        assert ga[name] == gb[name], f"{name} differs: {a} against {b}"


def landscape_twin(old: Path, new: Path) -> Path:
    """The landscape chart of the redesign that *old* (a chart folder built in the 4.3.83
    frame) stands for, until the engine writes one itself: every file copied into *new*
    (a new folder), every TIFF page turned a quarter turn clockwise (losslessly,
    `page_frame.turn_array`) and ``CHROMIQ_I1IO_FRAME "landscape"`` in the COPY of its
    `.ti2`. The side file and every other record are the old chart's, as the design keeps
    them (DESIGN.md 1.4)."""
    import shutil

    from workflow import print_frame
    from workflow.layout_engine import page_frame
    new.mkdir(parents=True, exist_ok=False)
    for p in sorted(old.iterdir()):
        if not p.is_file():
            continue
        if p.suffix.lower() in (".tif", ".tiff"):
            print_frame.rewrite_tiff(p, new / p.name, page_frame.turn_array)
        elif p.suffix == ".ti2":
            text = p.read_text(encoding="utf-8")
            head, sep, rest = text.partition("NUMBER_OF_FIELDS")
            assert sep, "a .ti2 without NUMBER_OF_FIELDS"
            (new / p.name).write_text(
                head + f'{page_frame.FRAME_KEYWORD} "{page_frame.LANDSCAPE}"\n' + sep + rest,
                encoding="utf-8")
        else:
            shutil.copyfile(p, new / p.name)
    return new
