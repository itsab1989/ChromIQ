"""THE 4.3.83 i1iO BUILD PATH, FROZEN, AS A TEST ORACLE (the i1iO redesign, 2026-12-01).

`tests/data/i1io_oracle_4383/build_path.tar.gz` holds the build path of release 4.3.83
exactly as tagged (``git archive v4.3.83``, commit 7be4398b8): `workflow/layout_engine`,
the i1iO chart modules of `workflow/i1io` (not its table package), `text_edge_fit`,
`hex_support`, `overhang` and `printer_edges`. It is used only by the tests, and never
changes: the redesign rewrites the live copies, the oracle says what 4.3.83 made.

`run_oracle` unpacks it and builds a list of i1iO recipes with it in a subprocess of the
same Python, Pillow and fonts (so nothing depends on the machine a digest was made on):
the frozen modules come first on `workflow.__path__`, everything else (core, the texts,
the data) is the live tree's. For each recipe it writes what 4.3.83 SAVED (the recipe
dict, `LayoutRecipe.to_dict`) and what it BUILT (the side file and the `.ti2`).

    python tests/_i1io_oracle.py ROOT ORACLE_DIR JOB.json     (the subprocess side)
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ARCHIVE = HERE / "data" / "i1io_oracle_4383" / "build_path.tar.gz"
#: the archive as committed (a changed oracle is a different oracle)
ARCHIVE_SHA256 = "727c3b211228abce10f8ed076b93133eb2adbf04cc37b5fb91d886cd3e2416a7"
#: the release the archive was made from
RELEASE = "v4.3.83"
COMMIT = "7be4398b87e1aa4a84fe1c54842a881e5cefb504"
DPI = 72
SEED = 4383
CHART_DATE = "2026-01-01"


def unpack(into: Path) -> Path:
    """The frozen tree, unpacked into *into* (a new folder); returns it."""
    into.mkdir(parents=True, exist_ok=True)
    with tarfile.open(ARCHIVE, "r:gz") as tar:
        for m in tar.getmembers():
            if not (m.isfile() or m.isdir()) or m.name.startswith(("/", "..")) or \
                    ".." in Path(m.name).parts:
                raise ValueError(f"unexpected member in the oracle archive: {m.name}")
        tar.extractall(into)
    return into


def archive_sha256() -> str:
    return hashlib.sha256(ARCHIVE.read_bytes()).hexdigest()


def build(recipe, out: Path, count=None) -> dict:
    """Build *recipe* (a `LayoutRecipe` of whichever tree is imported) into *out* the one
    way both sides do: its build kwargs, a fixed seed, date and resolution, one full page
    (or *count* patches) of a fixed patch set. Returns ``{"count", "error"}``."""
    import _i1io_baseline as base
    from workflow.layout_engine import chart, geometry, instruments, papers
    out.mkdir(parents=True, exist_ok=True)
    try:
        kw = recipe.build_kwargs()
        kw.update(seed=SEED, chart_date=CHART_DATE, dpi=DPI)
        if count is None:
            geom = instruments.geom_from_build_kwargs(kw)
            w, h = papers.dimensions_mm(kw["paper"])
            count = int(geometry.patches_per_sheet(geom, w, h))
        ti1 = base.write_ti1(out / "chart.ti1", max(1, int(count)))
        chart.build_chart(ti1, out / "chart", label_rule="argyll", **kw)
        return {"count": int(count), "error": ""}
    except Exception as exc:      # noqa: BLE001 - a refusal is a result too
        return {"count": count, "error": f"{type(exc).__name__}: {exc}"}


def geometry_of(folder: Path) -> dict:
    """The side file and the `.ti2` (without its clock) of the chart in *folder*, as text;
    None for a file that was not written."""
    out = {}
    for name in ("chart.i1io.json", "chart.ti2"):
        p = folder / name
        if not p.is_file():
            out[name] = None
            continue
        text = p.read_text(encoding="utf-8").replace("\r\n", "\n")
        if name.endswith(".ti2"):
            text = "\n".join(ln for ln in text.split("\n") if not ln.startswith("CREATED "))
        out[name] = text
    return out


def run_oracle(specs: "list[dict]", work: Path, timeout: int = 1200) -> "list[dict]":
    """Build every spec (``{"paper", "fields"}``: LayoutRecipe fields over 4.3.83's
    `default_recipe("IO2", paper)`) with the frozen 4.3.83 tree. Returns per spec
    ``{"saved": the recipe dict 4.3.83 saved, "count", "error", "folder"}``."""
    oracle = unpack(work / "oracle_tree")
    job = work / "job.json"
    job.write_text(json.dumps({"specs": specs, "out": str(work / "built")}),
                   encoding="utf-8")
    env = dict(os.environ)
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    env["CHROMIQ_SETTINGS_FILE"] = str(work / "oracle-settings.ini")
    r = subprocess.run([sys.executable, str(Path(__file__)), str(ROOT), str(oracle),
                        str(job)], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=timeout,
                       env=env, cwd=str(work))
    if r.returncode != 0:
        raise RuntimeError(f"the 4.3.83 oracle did not run:\n{r.stdout[-3000:]}\n"
                           f"{r.stderr[-6000:]}")
    return json.loads((work / "built" / "results.json").read_text(encoding="utf-8"))


def _subprocess_main(root: str, oracle: str, job: str) -> None:
    sys.path[:0] = [root, os.path.join(root, "tests")]
    import workflow
    workflow.__path__.insert(0, os.path.join(oracle, "workflow"))
    from dataclasses import replace

    import workflow.layout_engine as le
    import workflow.i1io as io
    import workflow.text_edge_fit as tef
    for mod in (le, io, tef):
        if not str(Path(mod.__file__).resolve()).startswith(str(Path(oracle).resolve())):
            raise SystemExit(f"not the frozen tree: {mod.__name__} from {mod.__file__}")
    from workflow.i1io import support
    support.set_enabled_for_this_process(True)
    from workflow.layout_engine.presets import LayoutRecipe, default_recipe
    spec = json.loads(Path(job).read_text(encoding="utf-8"))
    out = Path(spec["out"])
    out.mkdir(parents=True, exist_ok=True)
    results = []
    for i, s in enumerate(spec["specs"]):
        saved = replace(default_recipe("IO2", s["paper"]), **s["fields"]).to_dict()
        saved = json.loads(json.dumps(saved))
        folder = out / f"{i:04d}"
        res = build(LayoutRecipe.from_dict(saved), folder)
        results.append({"saved": saved, "folder": str(folder), **res})
    (out / "results.json").write_text(json.dumps(results), encoding="utf-8")


if __name__ == "__main__":
    _subprocess_main(*sys.argv[1:4])
