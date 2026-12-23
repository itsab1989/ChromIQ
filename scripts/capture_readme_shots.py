#!/usr/bin/env python3
"""Take the README's own pictures of the running app, light, dark and one neutral, from a simulated project.

    python scripts/capture_readme_shots.py <NEW folder>            # everything
    python scripts/capture_readme_shots.py <NEW folder> --only main --theme light

Writes ``<name>-light.png``, ``<name>-dark.png`` and ``3-measure-neutral.png`` into ``<folder>/pictures``. Look at every
picture, run ``scripts/check_doc_pictures.py`` on them, then copy them to ``docs/readme/``.

WHAT IS IN THE PICTURES IS SIMULATED, and nobody's data: the chart is made by the app's layout engine,
the "print" is worked out with a CMYK profile that comes with macOS, ArgyllCMS builds the
profile, and the i1iO 2 table is the simulated one of the test suite. No printer and no
instrument is used: programs that would open an instrument are refused, and Print is never
pressed.

The windows are the real ones, photographed by window id (``onscreen_capture.capture_window``),
so nothing has to be in front and nobody's keyboard is taken. The projects live in a folder of
their own below /tmp while the script runs, because the app shows file paths and a picture must
never show a user's folder; that folder is removed again at the end.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STAGE = Path("/tmp/ChromIQ-pictures")          # shown on screen, so short and neutral
NAME = "Photo-Printer-Glossy-Paper"
TITLE_NAME = "ChromIQ-Test-Chart"            # the first picture and the patch set editor
PRESET_NAME = "My-First-Chart"
TABLE_NAME = "Table-Chart"
CMYK = Path("/System/Library/ColorSync/Profiles/Generic CMYK Profile.icc")
ARGYLL = Path("/Applications/Argyll/bin")
#: A picture is at most this wide: sharp on a high-resolution display, small to load.
WIDTH = 1600                    # shown at 760 to 900 wide, so sharp on a fine screen too
_INSTRUMENT_TOOLS = {"chartread", "spotread", "dispcal", "dispread", "illumread", "ccxxmake",
                     "i1d3ccss", "oeminst", "spec2cie_inst", "chromiq-chartread"}


def simulate_measurement(ti2: Path, ti3: Path) -> None:
    """A made-up reading of the chart *ti2*: every patch as a press would print it."""
    import random
    from PIL import Image, ImageCms
    to_ink = ImageCms.buildTransform(
        ImageCms.createProfile("sRGB"), str(CMYK), "RGB", "CMYK",
        renderingIntent=ImageCms.Intent.PERCEPTUAL)
    to_lab = ImageCms.buildTransform(
        str(CMYK), ImageCms.createProfile("LAB"), "CMYK", "LAB",
        renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC)
    fields: list[str] = []
    rows: list[list[str]] = []
    where = ""
    for line in ti2.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if s.startswith("END_DATA"):
            if where == "data":
                break                          # the first table is the chart
            where = ""
        elif s == "BEGIN_DATA_FORMAT":
            where = "format"
        elif s == "BEGIN_DATA":
            where = "data"
        elif where == "format":
            fields += s.split()
        elif where == "data" and s:
            rows.append(s.split())
    col = {n: i for i, n in enumerate(fields)}
    rnd = random.Random(1)
    out = ["CTI3", "", 'DESCRIPTOR "Argyll Calibration Target chart information 3"',
           'ORIGINATOR "ChromIQ simulated reading"', 'KEYWORD "DEVICE_CLASS"',
           'DEVICE_CLASS "OUTPUT"', 'KEYWORD "COLOR_REP"', 'COLOR_REP "RGB_XYZ"',
           "NUMBER_OF_FIELDS 8", "BEGIN_DATA_FORMAT",
           "SAMPLE_ID SAMPLE_LOC RGB_R RGB_G RGB_B XYZ_X XYZ_Y XYZ_Z", "END_DATA_FORMAT",
           f"NUMBER_OF_SETS {len(rows)}", "BEGIN_DATA"]
    for row in rows:
        rgb = [float(row[col[c]]) for c in ("RGB_R", "RGB_G", "RGB_B")]
        dot = Image.new("RGB", (1, 1), tuple(round(v * 2.55) for v in rgb))
        lab = ImageCms.applyTransform(ImageCms.applyTransform(dot, to_ink), to_lab)
        l8, a8, b8 = lab.getpixel((0, 0))      # a and b count from 128
        light, a, b = (x + rnd.gauss(0, 0.15) for x in (l8 / 2.55, a8 - 128.0, b8 - 128.0))
        fy = (light + 16) / 116
        v = [100 * w * (f ** 3 if f > 6 / 29 else max(0.0, (f - 4 / 29) * 108 / 841))
             for w, f in ((0.9642, fy + a / 500), (1.0, fy), (0.8249, fy - b / 200))]
        out.append(" ".join([row[col["SAMPLE_ID"]], row[col["SAMPLE_LOC"]]]
                            + [f"{x:.4f}" for x in rgb + v]))
    out += ["END_DATA", ""]
    ti3.write_text("\n".join(out), encoding="utf-8")


def title_set() -> "list[tuple[float, float, float]]":
    """The patch set of the first picture, from ChromIQ's own patch set generator (Tools, New
    patch set, Generate colour sets): an even RGB cube and pastels, in the order it makes them.
    Without the cube's white patch, which looks like a gap in the chart. It is there for its
    looks: a chart to measure has its patches mixed, as in all the other pictures."""
    from workflow import patch_generators as sets
    return [p for p in sets.rgb_cube(7) if min(p) < 100] + sets.pastels(142)


def lay_out(ti1: Path, stem: Path, **options) -> None:
    """A chart laid out by ChromIQ's own layout engine, the app's default, and recorded beside
    it as the app records a chart it made (`ChartCreator._embed_layout_geometry`): without the
    record the app takes it for one made with printtarg and restores half of its settings."""
    for folder in (str(ROOT), str(ROOT / "scripts")):
        if folder not in sys.path:
            sys.path.insert(0, folder)
    from scripts.capture_screens import _merge_engine_geometry
    from workflow.layout_engine import chart as layout
    from workflow.layout_engine.presets import LayoutRecipe, stored_recipe
    result = layout.build_chart(str(ti1), stem, **options)
    assert _merge_engine_geometry(stem)
    sidecar = Path(f"{stem}.channels.json")
    doc = json.loads(sidecar.read_text(encoding="utf-8"))
    doc["layout"].update(seed=result.seed, color_rep=result.color_rep,
                         recipe=stored_recipe(LayoutRecipe.from_build_kwargs(options), result))
    sidecar.write_text(json.dumps(doc), encoding="utf-8")


def make_project() -> None:
    """Two projects: the chart of the first picture, and a chart as Guided makes it, randomised,
    with a simulated reading and the profile built from it."""
    sys.path.insert(0, str(ROOT))
    from core.file_manager import Project
    run = Project.create(STAGE / TITLE_NAME, TITLE_NAME).current_run()
    run.ensure_dir()
    ti2 = Path(run.chart_ti2)
    lines = ["CTI1", "", 'DESCRIPTOR "Argyll Calibration Target chart information 1"',
             'ORIGINATOR "ChromIQ"', 'APPROX_WHITE_POINT "95.106486 100.000000 108.844025"',
             'KEYWORD "COLOR_REP"', 'COLOR_REP "iRGB"',
             "NUMBER_OF_FIELDS 7", "BEGIN_DATA_FORMAT",
             "SAMPLE_ID RGB_R RGB_G RGB_B XYZ_X XYZ_Y XYZ_Z", "END_DATA_FORMAT",
             f"NUMBER_OF_SETS {len(title_set())}", "BEGIN_DATA"]
    to_xyz = ((41.2, 35.8, 18.0), (21.3, 71.5, 7.2), (1.9, 11.9, 95.0))
    for n, rgb in enumerate(title_set(), 1):
        lin = [(v / 100) ** 2.2 for v in rgb]
        xyz = [sum(k * v for k, v in zip(row, lin)) for row in to_xyz]
        lines.append(" ".join([str(n)] + [f"{v:.3f}" for v in rgb] + [f"{v:.4f}" for v in xyz]))
    ti1 = ti2.with_suffix(".ti1")
    ti1.write_text("\n".join(lines + ["END_DATA", ""]), encoding="utf-8")
    page = dict(instrument="i1", paper="A4", dpi=300, pscale=0.95,
                margins=(41.5, 9.0, 24.5, 26.0), use_instrument_margins=True,
                clip_content_mode="notes", clip_text="")
    lay_out(ti1, ti2.with_suffix(""), randomize=False, spacer_mode="colored",
            spacer_palette=["#808080"], **page)

    run = Project.create(STAGE / NAME, NAME).current_run()
    run.ensure_dir()
    ti2 = Path(run.chart_ti2)
    stem = ti2.with_suffix("")
    # the command Guided runs for one A4 page and an i1Pro
    subprocess.run([str(ARGYLL / "targen"), "-d2", "-f484", "-e4", "-B4", "-G", "-g28", stem.name],
                   cwd=stem.parent, check=True, timeout=1800, stdout=subprocess.DEVNULL)
    lay_out(ti2.with_suffix(".ti1"), stem, seed=4, **page)
    simulate_measurement(ti2, ti2.with_suffix(".ti3"))
    subprocess.run([str(ARGYLL / "colprof"), "-v0", "-qm", "-D" + NAME.replace("-", " "),
                    stem.name], cwd=stem.parent, check=True, timeout=1800)


#: The simulated later checks of the finished profile: when, and how far the printer drifted.
CHECKS = (("2026-06-12", 2.5), ("2026-07-10", 2.6), ("2026-08-14", 3.2), ("2026-09-11", 3.0),
          ("2026-10-16", 3.8), ("2026-11-13", 4.3), ("2026-12-11", 2.6))


def add_checks() -> None:
    """Verifications of the finished profile, each a made-up print a little beside its aim."""
    import random
    for folder in (str(ROOT), str(ROOT / "scripts")):
        if folder not in sys.path:
            sys.path.insert(0, folder)
    import make_report_demo as demo
    from core.file_manager import Project
    from workflow.measurement_report import _bradford_d65_to_d50, xyz_to_lab
    run = Project.load(STAGE / NAME).current_run()
    stem = f"{NAME}-verify"
    home = run.verifications_dir
    home.mkdir(parents=True, exist_ok=True)
    demo.run([ARGYLL / "targen", "-d2", "-G", "-e4", "-B4", "-s9", "-g21", "-f360", stem], home)
    lay_out(home / f"{stem}.ti1", home / stem, instrument="i1", paper="A4", dpi=150, seed=7)
    chart = (home / f"{stem}.ti2").read_text(encoding="utf-8")
    fields = chart.split("BEGIN_DATA_FORMAT", 1)[1].split("END_DATA_FORMAT", 1)[0].split()
    rows = [line.split() for line in
            chart.split("BEGIN_DATA\n", 1)[1].split("END_DATA", 1)[0].splitlines() if line.strip()]
    col = {n: i for i, n in enumerate(fields)}
    icc = Path(run.built_profile_icc())
    for day, drift in CHECKS:
        rnd = random.Random(day)
        out = ["CTI3", "", 'DESCRIPTOR "Argyll Calibration Target chart information 3"',
               'ORIGINATOR "ChromIQ simulated reading"', 'KEYWORD "DEVICE_CLASS"',
               'DEVICE_CLASS "OUTPUT"', 'KEYWORD "COLOR_REP"', 'COLOR_REP "RGB_XYZ"',
               "NUMBER_OF_FIELDS 8", "BEGIN_DATA_FORMAT",
               "SAMPLE_ID SAMPLE_LOC RGB_R RGB_G RGB_B XYZ_X XYZ_Y XYZ_Z", "END_DATA_FORMAT",
               f"NUMBER_OF_SETS {len(rows)}", "BEGIN_DATA"]
        for row in rows:
            aim = _bradford_d65_to_d50(*(float(row[col[c]]) for c in ("XYZ_X", "XYZ_Y", "XYZ_Z")))
            light, a, b = (v + rnd.gauss(0, 0.45 * drift) for v in xyz_to_lab(aim))
            light, b = light - 0.5 * drift, b + 0.5 * drift
            fy = (light + 16) / 116
            xyz = [90 * w * (f ** 3 if f > 6 / 29 else max(0.0, (f - 4 / 29) * 108 / 841))
                   for w, f in ((0.9642, fy + a / 500), (1.0, fy), (0.8249, fy - b / 200))]
            out.append(" ".join([row[col["SAMPLE_ID"]], row[col["SAMPLE_LOC"]]]
                                + [row[col[c]] for c in ("RGB_R", "RGB_G", "RGB_B")]
                                + [f"{v:.4f}" for v in xyz]))
        check = run.verification(f"{day}_100000")
        check.ensure_dir()
        target = Path(check.measurement_ti3)
        target.write_text("\n".join(out + ["END_DATA", ""]), encoding="utf-8")
        demo.stamp(target, f"{day}T10:00:00", instrument="X-Rite i1Pro 2")
        kept = demo.snapshot(check.dir, stem, home)
        demo.record(kept, stem, colour="through-profile", route="chromiq", intent="relative",
                    profile=icc, printed=f"{day}T09:00:00")


def _rounded(size, radius):
    """See-through window corners, so that no dark or light dots show on GitHub's page."""
    from PIL import Image, ImageDraw
    big = Image.new("L", (size[0] * 4, size[1] * 4), 0)
    ImageDraw.Draw(big).rounded_rectangle((2, 2, big.width - 3, big.height - 3), radius * 4, fill=255)
    return big.resize(size, Image.LANCZOS)


def save_smaller(path: Path) -> None:
    from PIL import Image
    im = Image.open(path).convert("RGB")
    if im.width > WIDTH:
        im = im.resize((WIDTH, round(im.height * WIDTH / im.width)), Image.LANCZOS)
    im.putalpha(_rounded(im.size, round(18 * im.width / 1600)))
    im.save(path, optimize=True)     # full colour: a palette of 256 merges patches of a chart


def worker(out: Path, part: str, theme: str) -> int:
    """One run of the app: one part of the pictures, one theme."""
    box = out / f"run-{part}-{theme}"
    for sub in ("sandbox/presets", "sandbox/logs"):
        (box / sub).mkdir(parents=True)
    os.environ["CHROMIQ_TREE"] = str(ROOT)
    os.environ["CHROMIQ_SETTINGS_FILE"] = str(box / "sandbox" / "settings.ini")
    os.environ["CHROMIQ_PRESETS_DIR"] = str(box / "sandbox" / "presets")
    os.environ["CHROMIQ_LOG_DIR"] = str(box / "sandbox" / "logs")
    for p in (ROOT / "scripts", ROOT):
        sys.path.insert(0, str(p))
    if part == "table":
        from workflow.i1io import support
        support.set_enabled_for_this_process(True)
    # before the window exists, which reads these once: more room for the chart itself
    from core.settings import AppSettings
    before = AppSettings()
    for key, value in (("hide_log_output", True), ("margin_inspector_show", False),
                       ("layout_info_show", False), ("margin_violation_notify", False),
                       ("show_location_being_edited", False),
                       ("measure_preview_legend", False)):
        before.set(key, value)
    from userdrive import Drive
    d = Drive(box, appearance=theme, size=(1500, 1000), time_limit_s=900)
    d.shots = out / "pictures"
    d.shots.mkdir(exist_ok=True)
    d.work = STAGE
    d.settings.set("custom_output_path", str(STAGE))
    d.settings.set("sound_enabled", False)
    d.settings.set("show_welcome_dialog", False)
    d.settings.set("check_updates_on_startup", False)
    if part == "table":
        d.settings.set("i1io_support_beta", True)
    from core import argyll_runner
    real_run = argyll_runner.ArgyllRunner.run

    def guarded(self, tool, args, cwd, *a, **k):
        if Path(str(tool)).name.split(".")[0] in _INSTRUMENT_TOOLS:
            d.note(f"refused {tool}")
            return None
        return real_run(self, tool, args, cwd, *a, **k)
    argyll_runner.ArgyllRunner.run = guarded

    def picture(widget, name):
        if d.shot(widget, f"{name}-{theme}"):
            save_smaller(d.shots / f"{name}-{theme}.png")

    script = {"main": _main_tabs, "report": _report, "table": _table, "charts": _charts}[part]
    return d.run(lambda drive: script(drive, picture))


def _idle(d, limit_s=300):
    end = time.monotonic() + limit_s
    calm = 0
    while time.monotonic() < end and calm < 5:
        calm = 0 if d.win._runner.is_running else calm + 1
        yield 200


def _open(d, name):
    d.open_project(name)
    yield 1500


def _main_tabs(d, picture):
    neutral = d.settings.get("appearance", "") == "neutral"      # the Measure tab only
    from core.file_manager import Project
    run = Project.load(STAGE / NAME).current_run()
    ti2 = Path(run.chart_ti2)
    ti3, icc = ti2.with_suffix(".ti3"), ti2.with_suffix(".icc")
    # Steps 1 and 2 as a user sees them: nothing measured yet, no profile yet.
    later = [(f, STAGE / f"later{f.suffix}") for f in (ti3, icc)]
    if not neutral:
        for f, kept in later:
            f.rename(kept)
        yield from _open(d, TITLE_NAME)
    tc = d.win._tab_chart
    d.goto_tab("chart")
    tc._switch_mode("guided")
    yield 1500
    if not neutral:
        picture(d.win, "1-create-chart")
    yield from _open(d, NAME)
    d.goto_tab("print")
    yield 1500
    # the owner's own printers are nobody's business
    combo = getattr(d.win._tab_print, "_printer_combo", None)
    if combo is not None and combo.isVisible():
        d.note("the printer list is visible: check the picture for a private name")
    if not neutral:
        picture(d.win, "2-print-chart")
    if not neutral:
        for f, kept in later:
            kept.rename(f)
        d.goto_tab("chart")
        yield from _open(d, NAME)
    mt = d.win._tab_measure
    scope = mt._replace_warning_scope()
    if scope is not None:
        mt._offer_silenced.add(scope)
    d.goto_tab("measure")
    yield 1500
    if not mt._overlay_cb.isChecked():
        mt._overlay_cb.setChecked(True)
    else:
        mt._show_overlay_from_existing_ti3()
    yield 1500
    picture(d.win, "3-measure")
    if neutral:
        return
    d.goto_tab("check")
    ck = d.win._tab_check
    ck.set_paths(ti3, icc, propagate=False)
    gp = ck._gamut_panel
    yield 800
    gp.set_icc_path(icc)
    gp._on_run()
    yield 800
    yield from _idle(d)
    yield 5000
    view = getattr(gp, "_web_view", None)
    if view is not None:                       # the 3D view redraws after a change of size
        size = view.size()
        view.resize(size.width() - 2, size.height())
        yield 400
        view.resize(size)
    yield 600
    gp._on_reset_view()
    yield 2000
    picture(d.win, "4-check-and-refine")


def _charts(d, picture):
    """The ready-made presets and the patch set editor. On the way it notes which program laid
    out the chart Guided makes with untouched settings: it has to be ChromIQ's own engine."""
    from core.file_manager import Project
    tc = d.win._tab_chart

    def laid_out_by(folder):
        side = sorted(Path(folder).glob("runs/run1/*.channels.json"))
        layout = json.loads(side[0].read_text(encoding="utf-8")).get("layout", {}) if side else {}
        return f"{layout.get('engine')}, recipe kept: {bool(layout.get('recipe'))}"

    shutil.rmtree(STAGE / PRESET_NAME, ignore_errors=True)
    Project.create(STAGE / PRESET_NAME, PRESET_NAME)
    yield from _open(d, PRESET_NAME)
    d.goto_tab("chart")
    tc._switch_mode("guided")
    yield 1200
    d.later(tc._generate_btn.click)
    yield 3000
    yield from _idle(d)
    d.note(f"Guided, untouched settings: laid out by {laid_out_by(STAGE / PRESET_NAME)}")
    tc._switch_mode("manual")
    yield 1200
    combo = tc._preset_combo
    from ui.tabs.tab_chart import KNUT_PRESETS
    want = next(p for p in KNUT_PRESETS if p.instrument == "i1" and p.paper == "A4"
                and p.patches == 484 and combo.findData(p.key) >= 0)
    row = combo.findData(want.key)
    d.note(f"preset: {combo.itemText(row)}")
    combo.setCurrentIndex(row)
    d.later(lambda: combo.activated.emit(row))
    yield 3000
    box = d.modal()
    if box is not None:                        # it asks before it replaces the chart above
        d.note(f"question: {d.modal_text(box)[:200]}")
        d.dog.claim(box)
        accept = [b for b in box.buttons() if box.buttonRole(b) == box.ButtonRole.AcceptRole]
        d.later((accept or box.buttons())[0].click)
    yield 3000
    yield from _idle(d)
    yield 1500
    d.note(f"preset: laid out by {laid_out_by(STAGE / PRESET_NAME)}")
    picture(d.win, "5-presets")
    yield from _open(d, TITLE_NAME)
    d.launch_tool("ti2_relayout")
    dlg = None
    for _ in range(100):
        yield 200
        dlg = d.top_dialog("Ti2RelayoutDialog")
        if dlg is not None:
            break
    dlg.resize(1400, 900)
    yield 4000
    picture(dlg, "6-patch-set-editor")
    dlg.reject()
    yield 800


def _report(d, picture):
    yield from _open(d, NAME)
    d.set_bar(run_type="verification")
    d.set_bar(run="run1")
    yield 1200
    d.launch_tool("measurement_report")
    dlg = None
    for _ in range(100):
        yield 200
        dlg = d.top_dialog("MeasurementReportDialog")
        if dlg is not None:
            break
    dlg.resize(1400, 1000)
    yield 3000
    dlg._generate_btn.click()                  # a saved report, as a user would have one
    yield 4000
    picture(dlg, "7-measurement-report")
    dlg.reject()
    yield 800


def _table(d, picture):
    """A page on the SIMULATED i1iO 2 table, photographed while its rows are being read."""
    import ui.i1io_table_window as W
    from ui.tiff_preview import _ProgressHeader
    from core.file_manager import Project
    from tests.i1io_table import bed_sim as B
    d.goto_tab("chart")
    shutil.rmtree(STAGE / TABLE_NAME, ignore_errors=True)       # not measured yet
    B.build_chart(STAGE, name=TABLE_NAME, count=528, dpi=200)
    yield from _open(d, TABLE_NAME)
    run = Project.load(STAGE / TABLE_NAME).current_run()
    stem = Path(run.chart_ti2).stem
    folder = Path(run.chart_ti2).parent
    sheet = json.loads((folder / f"{stem}.i1io.json").read_text(encoding="utf-8"))
    chart = B.Chart(run, sheet, sorted(folder.glob(f"{stem}*.tif")), [])
    sim = B.bed_window_sim(chart, B.Bed(chart.laid(0)), press=False, delay_s=0.02)
    sim.guided = False
    W.JOB_FACTORY = sim.factory
    d.goto_tab("measure")
    yield 1500
    mt = d.win._tab_measure
    d.later(mt._start_btn.click)
    answers = {
        "consent": "I understand, drive my table", "prepare": "Start", "ready_to_open": "Start",
        "start_up": "Start the table, my hands are away", "go": "Go",
        "sheet_laid": "The page is laid, and my hands are away from the table",
        "arm_felt": "It moves freely", "aimed": "Aimed", "reader_consent": "Open the instrument",
        "calibration_place": "Table's tile", "calibration_own_tile": "Ready",
        "calibration_reseated": "Seated", "cal_choice": "Table's tile",
        "stored_white_refused": "Go on", "report_after_step": "As described, my hands are away",
        "front_choice": "I will move the sheet",
        "first_visit": "Make this move, my hands are away",
        "row_identity": "It is the right sheet, and it was not moved",
        "home_offered": "Bring the arm home",
        "home_at_end": "Bring the arm home, my hands are away",
        "end_of_session": "Save and stop", "end": "Save and stop"}
    seen = None
    aimed_shot = reading_shot = False
    end = time.monotonic() + 420
    while time.monotonic() < end:
        yield 60
        w = getattr(mt, "_table_window", None)
        if w is None or getattr(w, "_finished", False):
            if seen is not None:
                break
            continue
        pop = w.popup()
        if pop is not None:
            d.dog.claim(pop)
        done = max([h.progress() or 0 for h in d.win.findChildren(_ProgressHeader)
                    if h.isVisible()] or [0])
        if w._busy or not w._buttons:
            if aimed_shot and not reading_shot and done > 45:
                picture(d.win, "8-i1io-table")
                reading_shot = True
                d.note(f"photographed at {done:.0f} %")
            continue
        key = (len(w.pages_shown), w._page_id)
        if key == seen:
            continue
        yield 400
        if w._busy or (len(w.pages_shown), w._page_id) != key:
            continue
        seen = key
        page = w._page_id
        d.note(f"page {page}: {[b.text() for b in w._buttons]}")
        if page == "aimed":
            aimed_shot = True
            sim.aim(w._last.detail["mark"])
        for box in getattr(w, "_tick_widgets", []) or []:
            if not box.isChecked():
                box.click()
        want = answers.get(page) or ("Close" if page == "done" else "Go on")
        button = next((b for b in w._buttons if b.text().replace("&&", "&") == want), None)
        if button is None:
            button = d.button(pop, "Not now") or w._buttons[0]
        d.later(button.click)
    assert reading_shot, "the table was never photographed while it was reading"


def wait_until_idle(seconds: float, limit_s: float = 3 * 3600) -> bool:
    """macOS: wait until keyboard and mouse were untouched for *seconds*, so that no window
    opens while somebody is working. False when that never happened within *limit_s*."""
    import re
    if sys.platform != "darwin" or seconds <= 0:
        return True
    end = time.monotonic() + limit_s
    while time.monotonic() < end:
        text = subprocess.run(["ioreg", "-c", "IOHIDSystem"], capture_output=True, encoding="utf-8", errors="replace",
                              timeout=30).stdout
        found = re.search(r'"HIDIdleTime" = (\d+)', text)
        if found and int(found.group(1)) / 1e9 >= seconds:
            return True
        time.sleep(2)
    return False


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("folder", type=Path)
    ap.add_argument("--only", choices=("main", "charts", "report", "table"), action="append")
    ap.add_argument("--theme", choices=("light", "dark"), action="append")
    ap.add_argument("--idle", type=float, default=10.0,
                    help="open a window only after this many seconds without input (macOS)")
    ap.add_argument("--worker", nargs=2, help=argparse.SUPPRESS)
    a = ap.parse_args()
    out = a.folder.resolve()
    if a.worker:
        return worker(out, *a.worker)
    if out.exists():
        sys.exit(f"{out} exists already; give a new folder")
    if STAGE.exists():
        sys.exit(f"{STAGE} exists already; remove it if no other run is using it")
    (out / "pictures").mkdir(parents=True)
    STAGE.mkdir()
    parts = a.only or ["main", "charts", "report", "table"]
    jobs = [(p, t) for p in parts for t in (a.theme or ["light", "dark"])]
    if "main" in parts and not a.theme:
        jobs.append(("main", "neutral"))       # one picture only, see _main_tabs
    worst = 0
    try:
        if parts != ["table"]:
            make_project()
        if "report" in parts:
            jobs.sort(key=lambda job: job[0] == "report")   # the checks come after the profile
        for part, theme in jobs:
            if not wait_until_idle(a.idle):
                print("the computer was in use all the time; nothing more was opened")
                worst = 5
                break
            if part == "report" and not (STAGE / NAME / "checked").exists():
                add_checks()
                (STAGE / NAME / "checked").touch()
            rc = subprocess.run([sys.executable, str(Path(__file__).resolve()), str(out),
                                 "--worker", part, theme], cwd=str(ROOT)).returncode
            print(f"== {part} {theme}: {rc}", flush=True)
            worst = max(worst, abs(rc))
    finally:
        shutil.rmtree(STAGE, ignore_errors=True)
    print(f"pictures: {out / 'pictures'}")
    return worst


if __name__ == "__main__":
    sys.exit(main())
