#!/usr/bin/env python3
"""TOOL: the i1iO reference set of release 4.3.83: record it, or compare a tree against it.

The i1iO chart is to be laid out on the standard layout (the i1iO redesign, step 0). With
default settings every chart must stay what 4.3.83 makes, and the table must be given the
same targets. This tool builds a fixed list of i1iO charts in the tree it is run in (fixed
patch set, seed and date, through the app's own kwargs: `tests/_i1io_baseline.build_case`)
and records, per chart:

* the side file (``.i1io.json``), the ``.ti2``, the strips file and the channels file: a
  digest of each, in full and without what a font decides (``_i1io_baseline.digest``);
* every TIFF page: shape, sample type and a digest of its pixels, as printed and turned a
  quarter turn clockwise (the landscape chart of the redesign must equal the second);
* the Create Chart preview: a digest of the picture `TiffPreview` shows for page 1 at a
  fixed size (offscreen, display only);
* the simulated table measuring page 1 (`tests/i1io_table`: the part C simulator, the
  simulated reader and the scripted person: open, calibrate, align, every row, home):
  the outcome of each step and every line sent to the table, so a target that moves by
  one table unit is seen.

The main cases' table lines are kept whole beside ``reference.json``
(``main_table_lines.json.gz``), so a moved target can be read, not only seen. Pages, side
files and ``.ti2`` files are not kept in the repository: ``record --keep DIR`` writes the
main cases' pages as PNG and their side files and ``.ti2`` files
(``main_files.json.gz``) into DIR, a new folder outside it, for comparisons by hand.

Pixels and fonts depend on the Pillow / FreeType build, the preview on the Qt build: those
parts are compared only where the environment is the one recorded (named in
``reference.json``); elsewhere they are reported as skipped, never as passed.

    python scripts/i1io_reference_set.py record --ref NEW_FOLDER [--keep NEW_FOLDER]
    python scripts/i1io_reference_set.py compare [--ref tests/data/i1io_4383_reference]
                                                 [--only GLOB] [--landscape]

``compare`` exits 1 on any difference and names every one. Settings are sandboxed: without
``CHROMIQ_SETTINGS_FILE`` the tool sets one inside a temporary folder it removes again.
Nothing is opened, printed or sent: the table is the simulator.
"""
from __future__ import annotations

import argparse
import fnmatch
import gzip
import hashlib
import json
import os
import platform
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REF = ROOT / "tests" / "data" / "i1io_4383_reference"
SCHEMA = 1

#: the geometry files of a chart (`_i1io_baseline.GEOMETRY_FILES`)
TEXT_FILES = ("chart.ti2", "chart.i1io.json", "chart.strips.json", "chart.channels.json")
#: the text files the main cases keep whole (the others by digest only)
KEPT_FILES = ("chart.ti2", "chart.i1io.json")
#: the preview's size on screen (logical pixels, offscreen, device pixel ratio 1)
PREVIEW_SIZE = (900, 900)


def _paths() -> None:
    for p in (str(ROOT), str(ROOT / "tests")):
        if p not in sys.path:
            sys.path.insert(0, p)


# ---- the cases ------------------------------------------------------------------------------

def _spec(paper="A4", door="manual", count="page", recipe=None, params=None, rep="RGB"):
    return {"door": door, "paper": paper, "count": count, "rep": rep,
            "recipe": dict(recipe or {}), "params": dict(params or {})}


def main_cases() -> "dict[str, dict]":
    """The redesign's matrix (DESIGN.md 5.1): square and the default (turned) honeycomb x A4
    and Letter x clip border off / on (Notes) x labels on / off, from Manual defaults; then
    Guided A4 and Letter, no aiming marks, A3 divided into pieces, a chart of two pages."""
    out: "dict[str, dict]" = {}
    for shape in ("square", "hex"):
        for paper in ("A4", "Letter"):
            for clip in ("noclip", "clip"):
                for labels in ("labels", "nolabels"):
                    r = {}
                    if shape == "hex":
                        r["i1io_hex"] = True
                    if clip == "clip":
                        r.update(i1io_clip_border=True, clip_content_mode="notes")
                    if labels == "nolabels":
                        r.update(show_strip_indicators=False, show_row_indicators=False)
                    out[f"m_{shape}_{paper}_{clip}_{labels}"] = _spec(paper, recipe=r)
    out["guided_A4"] = _spec("A4", door="guided")
    out["guided_Letter"] = _spec("Letter", door="guided")
    out["m_square_A4_nomarks"] = _spec("A4", recipe={"i1io_crosses": False})
    out["m_hex_A4_nomarks"] = _spec("A4", recipe={"i1io_hex": True, "i1io_crosses": False})
    out["m_square_A3_pieces"] = _spec("A3")
    out["m_hex_A3_pieces"] = _spec("A3", recipe={"i1io_hex": True})
    out["m_square_A4_two_pages"] = _spec("A4", count=700)
    out["m_hex_A4_two_pages"] = _spec("A4", count=1100, recipe={"i1io_hex": True})
    return out


def sweep_cases() -> "dict[str, dict]":
    """The parked branch's old-save sweep (wip/i1io-geometry,
    `test_i1io_instrument_limits_change_no_chart.py`): every case of the 4.3.65 baseline
    (`_i1io_baseline.cases`, Manual and Guided) and its eleven honeycombs."""
    _paths()
    import _i1io_baseline as base
    out = {f"s65_{n}": dict(c) for n, c in base.cases().items()}
    hexes = {}
    for paper in ("A4", "Letter", "4x6", "60x297"):
        tag = paper.replace("x", "by")
        hexes[f"hex_{tag}"] = (paper, {"i1io_hex": True})
        hexes[f"hex_{tag}_zigzag"] = (paper, {"i1io_hex": True, "i1io_hex_turned": False})
    hexes["hex_A4_typed_floor"] = ("A4", {"i1io_hex": True, "margin_top": 12.0,
                                          "margin_right": 5.0, "margin_bottom": 21.0,
                                          "margin_left": 16.0})
    hexes["hex_A4_noletters"] = ("A4", {"i1io_hex": True, "show_strip_indicators": False})
    hexes["hex_A4_clip"] = ("A4", {"i1io_hex": True, "i1io_clip_border": True,
                                   "clip_content_mode": "notes"})
    for n, (paper, r) in hexes.items():
        out[f"sweep_{n}"] = _spec(paper, recipe=r)
    return out


def all_cases() -> "dict[str, dict]":
    return {**main_cases(), **sweep_cases()}


# ---- the environment ------------------------------------------------------------------------

def environment() -> dict:
    from PIL import Image, features
    from PyQt6.QtCore import PYQT_VERSION_STR, QT_VERSION_STR
    app = _qapp()
    return {"pixels": {"pillow": Image.__version__,
                       "freetype": features.version("freetype2")},
            "preview": {"qt": QT_VERSION_STR, "pyqt": PYQT_VERSION_STR,
                        "qpa": app.platformName(),
                        "system": platform.system()}}


def _qapp():
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        app = QApplication(["i1io_reference_set"])
        app.setStyle("Fusion")
    return app


# ---- one chart ------------------------------------------------------------------------------

def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _pixels(path: Path) -> "tuple[dict, object]":
    import numpy as np
    import tifffile
    a = np.ascontiguousarray(tifffile.imread(str(path)))
    head = f"{a.shape}|{a.dtype.str}|".encode("ascii")
    turned = np.ascontiguousarray(np.rot90(a, k=-1, axes=(0, 1)))
    thead = f"{turned.shape}|{turned.dtype.str}|".encode("ascii")
    return ({"name": path.name, "shape": list(a.shape), "dtype": a.dtype.str,
             "pixels": _sha(head + a.tobytes()),
             "pixels_rot90cw": _sha(thead + turned.tobytes())}, a)


def _preview(tiffs: "list[Path]") -> dict:
    """What `TiffPreview` shows for page 1 (the fit view, as Create Chart's)."""
    from PyQt6.QtGui import QImage
    from ui.tiff_preview import TiffPreview
    app = _qapp()
    pv = TiffPreview()
    try:
        # Since 4.3.141 the sheet keeps a small gap at the left and right of the preview
        # (`TiffPreview.AT_REST`). The recorded pictures have none, so they are compared without
        # it; `tests/test_i1io_4383_reference_set.py` holds the gap itself.
        if hasattr(pv, "set_room"):
            pv.set_room(0, 0, 0, 0)
        pv.resize(*PREVIEW_SIZE)
        pv.show()
        pv.load_tiff([Path(t) for t in tiffs])
        for _ in range(3):
            app.processEvents()
        pv._repaint_label()
        app.processEvents()
        pm = pv._img_label.pixmap()
        img = pm.toImage().convertToFormat(QImage.Format.Format_RGB32)
        ptr = img.constBits()
        ptr.setsize(img.sizeInBytes())
        head = f"{img.width()}x{img.height()}|{img.bytesPerLine()}|".encode("ascii")
        return {"rotation": pv.view_rotation(), "size": [img.width(), img.height()],
                "label": [pv._img_label.width(), pv._img_label.height()],
                "paint_border": pv._paint_border, "pixmap": _sha(head + bytes(ptr))}
    finally:
        pv.hide()
        pv.deleteLater()
        app.processEvents()


def _table(sheet: dict, work: Path) -> dict:
    """The simulated table measuring page 1: open, calibrate, align, every row, home."""
    from tests.i1io_table import job_harness as H
    from tests.i1io_table import reader_sim as RS
    steps: "list[list[str]]" = []
    try:
        aims = H.demo_aims(sheet)
    except Exception as exc:  # noqa: BLE001 — a chart the plan refuses is a result too
        return {"steps": [["aims", "refused", type(exc).__name__ + ": " + str(exc)]],
                "lines": 0, "received": [], "sha256": _sha(b""), "violations": []}
    job, sim, _helper, _run = RS.make_reading_job(work, sheet=sheet, aims=aims,
                                                  ask_after_each_step=False)
    person = H.Person(job, sim)
    ok = True
    for s in ("open", "calibrate", "align"):
        r = person.drive(getattr(job, s)())
        steps.append([s, str(r.kind), str(r.reason or "")])
        if not r.ok:
            ok = False
            break
    if ok:
        while job.rows_left():
            r = person.drive(job.read_row())
            steps.append(["read_row", str(r.kind), str(r.reason or "")])
            if not r.ok:
                break
        r = person.drive(job.home())
        steps.append(["home", str(r.kind), str(r.reason or "")])
    r = job.close()
    steps.append(["close", str(r.kind), str(r.reason or "")])
    received = [str(x) for x in sim.received]
    return {"steps": steps, "lines": len(received), "received": received,
            "sha256": _sha("\n".join(received).encode("utf-8")),
            "violations": [str(v) for v in sim.violations]}


#: the `.ti2` keyword of the redesign's landscape charts (`page_frame.FRAME_KEYWORD`)
FRAME_KEYWORD = "CHROMIQ_I1IO_FRAME"


def _frame_of_text(text: str) -> str:
    for line in text.splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) == 2 and parts[0] == FRAME_KEYWORD:
            return parts[1].strip().strip('"')
    return "upright"


def _unmarked(text: str) -> str:
    return "".join(ln for ln in text.splitlines(keepends=True)
                   if not ln.startswith(FRAME_KEYWORD))


def build_record(name: str, spec: dict, work: Path, keep: "Path | None" = None,
                 tweak=None, landscape: bool = False) -> "tuple[dict, dict]":
    """Build case *name* in *work* (a new folder) and return (its record, its texts:
    the four text files and the table's lines)."""
    _paths()
    import _i1io_baseline as base
    out = work / "chart"
    if landscape:
        # as the app builds an i1iO chart: a landscape chart (the redesign)
        inner = tweak

        def tweak(kw, inner=inner):
            kw = (inner(kw) or kw) if inner is not None else kw
            kw["i1io_landscape"] = True
            return kw
    files = base.build_case(name, spec, out, tweak)
    rec: dict = {"files": {}, "pages": []}
    texts: dict = {}
    for f in TEXT_FILES:
        p = out / f
        if not p.is_file():
            rec["files"][f] = None
            continue
        rec["files"][f] = {"full": base.digest(p, fonts=True),
                           "no_fonts": base.digest(p, fonts=False)}
        texts[f] = p.read_text(encoding="utf-8")
        if f == "chart.ti2":
            rec["frame"] = _frame_of_text(texts[f])
            if rec["frame"] != "upright":
                # the same digests with the frame's keyword taken out: a landscape
                # chart of the redesign is the 4.3.83 chart plus that one line
                plain = out / "unmarked.ti2"
                plain.write_text(_unmarked(texts[f]), encoding="utf-8")
                rec["files"][f]["full_unmarked"] = base.digest(plain, fonts=True)
                rec["files"][f]["no_fonts_unmarked"] = base.digest(plain, fonts=False)
                plain.unlink()
    tiffs = sorted(p for p in files if p.suffix.lower() in (".tif", ".tiff"))
    for t in tiffs:
        info, arr = _pixels(t)
        rec["pages"].append(info)
        if keep is not None:
            from PIL import Image
            keep.mkdir(parents=True, exist_ok=True)
            if arr.dtype.kind == "u" and arr.itemsize == 1 and arr.ndim == 3 \
                    and arr.shape[2] in (3, 4):
                Image.fromarray(arr).save(keep / f"{name}__{t.stem}.png", optimize=True)
    rec["preview"] = _preview(tiffs) if tiffs else None
    sheet = json.loads((out / "chart.i1io.json").read_text(encoding="utf-8"))
    (work / "table").mkdir()
    rec["table"] = _table(sheet, work / "table")
    texts["table"] = rec["table"].pop("received")
    return rec, texts


# ---- record and compare ---------------------------------------------------------------------

def _select(cases: dict, only: "str | None") -> dict:
    if not only:
        return cases
    return {n: c for n, c in cases.items() if fnmatch.fnmatch(n, only)}


def _sandbox_settings() -> "Path | None":
    if os.environ.get("CHROMIQ_SETTINGS_FILE"):
        return None
    d = Path(tempfile.mkdtemp(prefix="chromiq-i1io-ref-"))
    os.environ["CHROMIQ_SETTINGS_FILE"] = str(d / "settings.ini")
    return d


def _enable_i1io():
    from workflow.i1io import support
    support.set_enabled_for_this_process(True)


def panel_recipe(spec: dict) -> dict:
    """The recipe Create Chart's Manual panel makes for a main case: the i1iO chosen, the
    paper, then each asked option set through its own control (the panel moves the margins
    with the clip border and the labels, as a person sees it). Returned as the fields that
    differ from `presets.default_recipe("IO2", paper)`, which is what `build_case` replaces.
    Worked out when the set is RECORDED and stored in its spec, so a later tree builds the
    recipe 4.3.83's panel made (an old save, for that tree)."""
    from dataclasses import fields

    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    from workflow.layout_engine.presets import default_recipe
    app = _qapp()
    asked = spec["recipe"]
    p = LayoutOptionsPanel(with_selectors=True)
    try:
        p._i1io_support = True
        p.instr.setCurrentIndex(p.instr.findData("IO2"))
        p.paper.setCurrentIndex(p.paper.findData(spec["paper"]))
        if asked.get("i1io_hex"):
            p.i1io_shape.setCurrentIndex(p.i1io_shape.findData("hex"))
        if asked.get("i1io_clip_border"):
            p.clip_enable.setCurrentIndex(p.clip_enable.findData("on"))
            p.clip_content_mode.setCurrentIndex(
                p.clip_content_mode.findData(asked.get("clip_content_mode", "notes")))
        # clicked, as a person does (the row box records only a touched state)
        if asked.get("show_strip_indicators") is False and p.show_indicators.isChecked():
            p.show_indicators.click()
        if asked.get("show_row_indicators") is False and p.show_row_indicators.isChecked():
            p.show_row_indicators.click()
        if asked.get("i1io_crosses") is False:
            p.i1io_marks_box.setCurrentIndex(p.i1io_marks_box.findData(False))
        app.processEvents()
        got = p.get_recipe()
    finally:
        p.deleteLater()
        app.processEvents()
    base = default_recipe("IO2", spec["paper"])
    out = {}
    for f in fields(got):
        if f.name in ("dpi", "seed"):
            continue
        v = getattr(got, f.name)
        if v != getattr(base, f.name):
            out[f.name] = v
    for k, v in asked.items():
        if out.get(k, getattr(got, k)) != v:
            raise SystemExit(f"the panel did not take {k}={v!r} ({getattr(got, k)!r})")
    return json.loads(json.dumps(out))


def record(ref: Path, keep: "Path | None" = None, only: "str | None" = None,
           log=print) -> dict:
    if ref.exists():
        raise SystemExit(f"{ref} exists: record writes a NEW folder")
    if keep is not None and keep.exists():
        raise SystemExit(f"{keep} exists: --keep takes a NEW folder")
    _paths()
    _enable_i1io()
    cases = _select(all_cases(), only)
    main = set(main_cases())
    doc = {"schema": SCHEMA, "made_by": "scripts/i1io_reference_set.py",
           "environment": environment(), "preview_size": list(PREVIEW_SIZE), "cases": {}}
    bundle_files: dict = {}
    bundle_table: dict = {}
    with tempfile.TemporaryDirectory(prefix="chromiq-i1io-ref-") as tmp:
        for i, (name, spec) in enumerate(sorted(cases.items()), 1):
            if name in main and spec["door"] == "manual":
                spec = {**spec, "asked": spec["recipe"], "recipe": panel_recipe(spec)}
            rec, texts = build_record(name, spec, Path(tmp) / name,
                                      keep if name in main else None)
            doc["cases"][name] = {"spec": spec, **rec}
            if name in main:
                bundle_files[name] = {k: texts[k] for k in KEPT_FILES if k in texts}
                bundle_table[name] = texts["table"]
            log(f"[{i}/{len(cases)}] {name}: {len(rec['pages'])} page(s), "
                f"{rec['table']['lines']} table lines")
            shutil.rmtree(Path(tmp) / name, ignore_errors=True)
    ref.mkdir(parents=True)
    (ref / "reference.json").write_text(json.dumps(doc, indent=0, sort_keys=True) + "\n",
                                        encoding="utf-8")
    outs = [(ref / "main_table_lines.json.gz", bundle_table)]
    if keep is not None:
        keep.mkdir(parents=True, exist_ok=True)
        outs.append((keep / "main_files.json.gz", bundle_files))
    for path, data in outs:
        raw = json.dumps(data, sort_keys=True).encode("utf-8")
        # a fixed time stamp: the same set gives the same bytes
        with open(path, "wb") as fh:
            with gzip.GzipFile(fileobj=fh, mode="wb", mtime=0, filename="") as gz:
                gz.write(raw)
    return doc


def load(ref: Path = DEFAULT_REF) -> dict:
    return json.loads((ref / "reference.json").read_text(encoding="utf-8"))


def load_bundle(ref: Path, which: str) -> dict:
    with gzip.open(ref / which, "rb") as gz:
        return json.loads(gz.read().decode("utf-8"))


def compare_record(name: str, want: dict, got: dict, env_ref: dict, env_now: dict
                   ) -> "tuple[list[str], list[str]]":
    """(differences, parts skipped because the environment differs) of one case."""
    diffs: "list[str]" = []
    skipped: "list[str]" = []
    same_pixels = env_ref["pixels"] == env_now["pixels"]
    same_preview = env_ref["preview"] == env_now["preview"] and same_pixels
    key = "full" if same_pixels else "no_fonts"
    if not same_pixels:
        skipped.append(f"{name}: page pixels and font-dependent file fields "
                       f"(Pillow/FreeType {env_now['pixels']} != {env_ref['pixels']})")
    # A LANDSCAPE CHART OF THE REDESIGN against an upright reference (4.3.83): its pages
    # must be the reference's turned a quarter turn clockwise, its `.ti2` the reference's
    # plus the frame's keyword, its preview the same picture shown without a turn
    turned = (got.get("frame", "upright") == "landscape"
              and want.get("frame", "upright") == "upright")
    for f in TEXT_FILES:
        w, g = want["files"].get(f), got["files"].get(f)
        if (w is None) != (g is None):
            diffs.append(f"{name}: {f} {'missing' if g is None else 'appeared'}")
        elif w is not None:
            wk = w.get(key + "_unmarked", w[key])
            gk = g.get(key + "_unmarked", g[key])
            if wk != gk:
                diffs.append(f"{name}: {f} differs ({key})")
    if got.get("frame", "upright") != want.get("frame", "upright") and not turned:
        diffs.append(f"{name}: frame {got.get('frame')} != {want.get('frame')}")
    wp, gp = want["pages"], got["pages"]
    if [p["name"] for p in wp] != [p["name"] for p in gp]:
        diffs.append(f"{name}: pages {[p['name'] for p in gp]} != {[p['name'] for p in wp]}")
    for a, b in zip(wp, gp):
        shape = list(a["shape"])
        if turned:
            shape[0], shape[1] = shape[1], shape[0]
        if shape != b["shape"] or a["dtype"] != b["dtype"]:
            diffs.append(f"{name}: {a['name']} is {b['shape']} {b['dtype']}, "
                         f"was {a['shape']} {a['dtype']}")
        elif same_pixels and (a["pixels_rot90cw"] if turned else a["pixels"]) != b["pixels"]:
            diffs.append(f"{name}: {a['name']} pixels differ")
    if same_preview:
        wv, gv = dict(want["preview"] or {}), dict(got["preview"] or {})
        if turned:
            # shown as it lies on the table either way: turned on screen (4.3.83)
            # or turned in the file (the redesign); the picture is the same
            wv.pop("rotation", None)
            if gv.pop("rotation", 0) != 0:
                diffs.append(f"{name}: a landscape chart is turned again on screen")
        # The line above the preview is slimmer since 4.3.141, so the picture area may be higher
        # than the recorded one, by no more than that; the picture in it is compared to the pixel.
        wl, gl = wv.pop("label", None), gv.pop("label", None)
        area_ok = wl == gl or bool(wl and gl and wl[0] == gl[0] and 0 <= gl[1] - wl[1] <= 6)
        if wv != gv or not area_ok:
            diffs.append(f"{name}: preview differs: {got['preview']} != {want['preview']}")
    elif want["preview"] is not None:
        skipped.append(f"{name}: preview (Qt {env_now['preview']} != {env_ref['preview']})")
    wt, gt = want["table"], got["table"]
    for k in ("steps", "lines", "sha256", "violations"):
        if wt[k] != gt[k]:
            diffs.append(f"{name}: table {k} differs: {gt[k] if k != 'sha256' else ''}"
                         f"{'' if k == 'sha256' else ' != ' + str(wt[k])}")
    return diffs, skipped


def compare_case(name: str, ref: Path = DEFAULT_REF, doc: "dict | None" = None,
                 tweak=None, landscape: bool = False) -> "tuple[list[str], list[str]]":
    """Build case *name* in this tree and compare it with the reference. *landscape*:
    built as the app builds an i1iO chart since the redesign (a landscape chart: the
    reference's pages turned, its `.ti2` plus the frame's keyword, the same preview)."""
    _paths()
    _enable_i1io()
    doc = doc or load(ref)
    want = doc["cases"][name]
    with tempfile.TemporaryDirectory(prefix="chromiq-i1io-ref-") as tmp:
        got, _texts = build_record(name, want["spec"], Path(tmp) / name, tweak=tweak,
                                   landscape=landscape)
    return compare_record(name, want, got, doc["environment"], environment())


def compare(ref: Path = DEFAULT_REF, only: "str | None" = None, log=print,
            landscape: bool = False) -> int:
    doc = load(ref)
    if doc.get("schema") != SCHEMA:
        log(f"reference schema {doc.get('schema')} is not {SCHEMA}")
        return 1
    names = sorted(_select(doc["cases"], only))
    listed = set(all_cases())
    stray = sorted(set(doc["cases"]) ^ listed) if not only else []
    diffs: "list[str]" = [f"case list differs: {n}" for n in stray]
    skipped: "list[str]" = []
    for i, name in enumerate(names, 1):
        d, s = compare_case(name, ref, doc, landscape=landscape)
        diffs += d
        skipped += s
        log(f"[{i}/{len(names)}] {name}: {'SAME' if not d else 'DIFFERS'}")
    for s in skipped:
        log("skipped: " + s)
    for d in diffs:
        log("DIFF: " + d)
    log(f"{len(names)} case(s), {len(diffs)} difference(s), {len(skipped)} part(s) skipped")
    return 1 if diffs else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record", help="build the set in this tree into a NEW folder")
    r.add_argument("--ref", type=Path, required=True)
    r.add_argument("--keep", type=Path, help="a NEW folder for the main cases' pages as PNG")
    r.add_argument("--only", help="only the cases matching this pattern")
    c = sub.add_parser("compare", help="build the set in this tree and compare")
    c.add_argument("--ref", type=Path, default=DEFAULT_REF)
    c.add_argument("--only", help="only the cases matching this pattern")
    c.add_argument("--landscape", action="store_true",
                   help="build as the app builds an i1iO chart since the redesign")
    a = ap.parse_args(argv)
    made = _sandbox_settings()
    try:
        if a.cmd == "record":
            doc = record(a.ref.resolve(), a.keep.resolve() if a.keep else None, a.only)
            print(f"recorded {len(doc['cases'])} case(s) into {a.ref}")
            return 0
        return compare(a.ref.resolve(), a.only, landscape=a.landscape)
    finally:
        if made is not None:
            shutil.rmtree(made, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
