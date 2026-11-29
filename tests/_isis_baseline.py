"""THE i1iSis CHARTS OF 4.3.69 ON PAPERS THE MODEL TAKES, AS THEY WERE.

Charts in pieces (`workflow.isis.pieces`) must not change a chart on a paper
the chosen model takes as it is (the owner's ruling: such a paper is one
chart, as before). This module builds a fixed list of i1iSis charts (fixed
patch set, shuffle seed and date) through the app's own kwargs (Guided:
`ChartCreator._engine_kwargs`, Manual: the recipe's `build_kwargs`), writes
the i1Profiler test chart and its order file, and makes a digest of every
file. The digests of the geometry files of 4.3.69 are stored in
``tests/data/isis_baseline_4369.json`` (`test_isis_baseline_4369.py`
compares); the whole files, page images included, are compared outside the
repository by the maintainer's own copy of the digests, made by this module
with ``fonts=True``.

What a digest leaves out: the clock (``CREATED`` of a ``.ti2``, the
``CreationDate`` of the test chart, the ``.ti2``'s checksum in the order file); in the
repository's digests also what a font decides (`_i1io_baseline.FONT_KEYS`),
because fonts differ between machines.
"""
from __future__ import annotations

import json
from pathlib import Path

import _i1io_baseline as io_base

SEED = 4369
CHART_DATE = "2026-01-01"
DPI = 150

#: Papers each model takes as they are (portrait).
PAPERS = {"standard": ("A4", "Letter", "Legal", "148x210", "127x178",
                       "203x254"),
          "xl": ("A4", "Letter", "A3", "11x17", "329x483")}


def cases() -> "dict[str, dict]":
    out: "dict[str, dict]" = {}

    def add(name, **kw):
        out[name] = {"door": "manual", "paper": "A4", "model": "standard",
                     "count": "page", "rep": "RGB", "recipe": {},
                     "params": {}, **kw}

    for model, papers in PAPERS.items():
        for paper in papers:
            tag = f"{model}_{paper.replace('x', 'by')}"
            add(f"guided_{tag}", door="guided", paper=paper, model=model)
            add(f"manual_{tag}", paper=paper, model=model,
                recipe=({"margin_top": 3.0, "margin_bottom": 3.0}
                        if paper == "127x178" else {}))
    for model in ("standard", "xl"):
        add(f"guided_{model}_A4_two_pages", door="guided", model=model,
            count=1100)
        add(f"guided_{model}_A4_band", door="guided", model=model,
            params={"isis_notes_band": True})
    add("manual_A4_barcode", recipe={"isis_barcode": True})
    add("manual_A4_tight", recipe={"isis_tight": True})
    add("manual_A4_band_trailer", recipe={"isis_notes_band": True,
                                          "isis_notes_place": "trailer",
                                          "clip_content_mode": "notes"})
    add("manual_A4_letters_rows", recipe={"show_strip_indicators": True,
                                          "show_row_indicators": True})
    add("manual_A4_8mm", recipe={"patch_w_mm": 8.0, "patch_h_mm": 8.0})
    add("manual_A4_header56", recipe={"isis_header_mm": 56.0})
    add("manual_A4_cmyk", rep="CMYK", count=400)
    add("manual_A4_calibration", count=96, ramps=True,
        params={"cal_target": True})
    add("manual_A4_verification", count=150,
        params={"target_name": "Proof-verify"})
    add("manual_xl_A3_two_pages", model="xl", paper="A3", count=4000)
    return out


def build_case(name: str, spec: dict, out: Path) -> "list[Path]":
    """Build case *name* into *out* (a new folder), with the i1Profiler
    export beside it, and return its files."""
    from dataclasses import replace

    from workflow.chart_creator import ChartParams
    from workflow.isis.export import write_isis_export
    from workflow.layout_engine import chart, presets
    from workflow.isis import chart as isis_chart
    out.mkdir(parents=True, exist_ok=True)
    recipe = None
    params = dict(spec["params"])
    if spec["door"] == "manual":
        recipe = presets.default_recipe("XRISIS", spec["paper"])
        recipe = replace(recipe, dpi=DPI, seed=SEED, isis_model=spec["model"],
                         **spec["recipe"])
    else:
        params.setdefault("isis_model", spec["model"])
    p = ChartParams(instrument="XRISIS", paper=spec["paper"],
                    is_manual=recipe is not None, tiff_dpi=DPI,
                    layout_recipe=recipe, chart_date=CHART_DATE,
                    **{"target_name": "Proof", **params})
    creator = io_base._creator()
    kw = creator._engine_kwargs(p)
    kw["seed"], kw["chart_date"] = SEED, CHART_DATE
    count = spec["count"]
    if count == "page":
        count = isis_chart.capacity(kw)
    stem = "chart"
    ti1 = io_base.write_ti1(out / f"{stem}.ti1", int(count), spec["rep"],
                            bool(spec.get("ramps")))
    result = chart.build_chart(ti1, out / stem, label_rule="argyll",
                               ramps_per_strip=bool(p.cal_target), **kw)
    creator._write_channel_sidecar(out, stem, p, engine="chromiq")
    strips = (out / f"{stem}.strips.json").read_bytes()
    creator._embed_layout_geometry(out, stem, result, p)
    (out / f"{stem}.strips.json").write_bytes(strips)
    write_isis_export(out / f"{stem}.ti2", out, stem)
    return sorted(f for f in out.iterdir() if f.is_file())


def digest(path: Path, fonts: bool = True) -> str:
    """`_i1io_baseline.digest`, and without the clock of the i1Profiler test
    chart (its ``CreationDate`` lines) and of the order file (the checksum
    of the ``.ti2``, whose ``CREATED`` line is the clock)."""
    import hashlib
    import re
    if path.suffix == ".txf":
        data = re.sub(rb"<cc:CreationDate>[^<]*</cc:CreationDate>", b"",
                      path.read_bytes())
        return hashlib.sha256(data).hexdigest()
    if path.name.endswith(".order.json"):
        doc = json.loads(path.read_text(encoding="utf-8"))
        doc.pop("chart_sha256", None)
        return hashlib.sha256(json.dumps(doc).encode("utf-8")).hexdigest()
    return io_base.digest(path, fonts=fonts)


#: The files whose digests the repository keeps (no pixels).
GEOMETRY_FILES = ("chart.ti2", "chart.isis.json", "chart.strips.json",
                  "chart.channels.json", "chart-i1profiler-isis.txf",
                  "chart-i1profiler-isis.order.json")


def digests(folder: Path, fonts: bool) -> dict:
    names = GEOMETRY_FILES if not fonts else sorted(
        f.name for f in folder.iterdir() if f.is_file())
    return {n: digest(folder / n, fonts=fonts) for n in names
            if (folder / n).is_file()}


if __name__ == "__main__":         # the maintainer's own copy, whole files
    import os
    import sys
    import tempfile
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from workflow.isis import support
    support.set_enabled_for_this_process(True)
    target = Path(sys.argv[1])
    got = {}
    with tempfile.TemporaryDirectory(prefix="chromiq-isis-base-") as tmp:
        for n, spec in sorted(cases().items()):
            build_case(n, spec, Path(tmp) / n)
            got[n] = digests(Path(tmp) / n, fonts="--repo" not in sys.argv)
    target.write_text(json.dumps({"cases": got}, indent=1, sort_keys=True),
                      encoding="utf-8")
