#!/usr/bin/env python3
"""Take the README's own pictures of the running app, light, dark and one neutral, from a simulated project.

    python scripts/capture_readme_shots.py <NEW folder>            # everything
    python scripts/capture_readme_shots.py <NEW folder> --only main --theme light

Writes ``<name>-light.png``, ``<name>-dark.png`` and ``3-measure-neutral.png`` into ``<folder>/pictures``,
and the landing page's set (for ``splice_landing_shots.py``) into ``<folder>/landing``.
 Look at every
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
ARGYLL = Path("/Applications/Argyll/bin")
#: A picture is at most this wide: sharp on a high-resolution display, small to load.
WIDTH = 1600                    # shown at 760 to 900 wide, so sharp on a fine screen too
_INSTRUMENT_TOOLS = {"chartread", "spotread", "dispcal", "dispread", "illumread", "ccxxmake",
                     "i1d3ccss", "oeminst", "spec2cie_inst", "chromiq-chartread"}


def printed_lab(rgb) -> "tuple[float, float, float]":
    """The one made-up printer behind every reading in the pictures: L*a*b* (D50) of the device
    colour *rgb* (0..100) on a glossy photo paper. Paper white is L* 95.5 and a touch cool, black
    is L* 5, and the more colourful a patch is, the more of its colour the ink loses."""
    from workflow.measurement_report import _bradford_d65_to_d50, xyz_to_lab
    lin = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
           for v in (max(0.0, min(1.0, c / 100)) for c in rgb)]
    d65 = [sum(k * v for k, v in zip(row, lin)) for row in
           ((0.4124, 0.3576, 0.1805), (0.2126, 0.7152, 0.0722), (0.0193, 0.1192, 0.9505))]
    light, a, b = xyz_to_lab(_bradford_d65_to_d50(*d65))
    keep = 1 / (1 + (a * a + b * b) ** 0.5 / 420)
    tint = (light / 100) ** 2
    return 5 + 0.905 * light, a * keep + 0.3 * tint, b * keep - 1.5 * tint


def lab_xyz(lab) -> "list[float]":
    light, a, b = lab
    fy = (light + 16) / 116
    return [100 * w * (f ** 3 if f > 6 / 29 else max(0.0, (f - 4 / 29) * 108 / 841))
            for w, f in ((0.9642, fy + a / 500), (1.0, fy), (0.8249, fy - b / 200))]


def chart_rows(ti2: Path) -> "tuple[dict, list[list[str]]]":
    """The columns and the patches of the chart *ti2* (its first table)."""
    text = ti2.read_text(encoding="utf-8")
    fields = text.split("BEGIN_DATA_FORMAT", 1)[1].split("END_DATA_FORMAT", 1)[0].split()
    data = text.split("BEGIN_DATA\n", 1)[1].split("END_DATA", 1)[0]
    return ({n: i for i, n in enumerate(fields)},
            [line.split() for line in data.splitlines() if line.strip()])


def write_reading(ti2: Path, ti3: Path, printed) -> None:
    """A made-up reading of *ti2*: ``printed(number, device colour)`` is each patch's L*a*b*."""
    col, rows = chart_rows(ti2)
    out = ["CTI3", "", 'DESCRIPTOR "Argyll Calibration Target chart information 3"',
           'ORIGINATOR "ChromIQ simulated reading"', 'KEYWORD "DEVICE_CLASS"',
           'DEVICE_CLASS "OUTPUT"', 'KEYWORD "COLOR_REP"', 'COLOR_REP "RGB_XYZ"',
           "NUMBER_OF_FIELDS 8", "BEGIN_DATA_FORMAT",
           "SAMPLE_ID SAMPLE_LOC RGB_R RGB_G RGB_B XYZ_X XYZ_Y XYZ_Z", "END_DATA_FORMAT",
           f"NUMBER_OF_SETS {len(rows)}", "BEGIN_DATA"]
    for n, row in enumerate(rows):
        rgb = [float(row[col[c]]) for c in ("RGB_R", "RGB_G", "RGB_B")]
        out.append(" ".join([row[col["SAMPLE_ID"]], row[col["SAMPLE_LOC"]]]
                            + [f"{v:.4f}" for v in rgb + lab_xyz(printed(n, rgb))]))
    ti3.write_text("\n".join(out + ["END_DATA", ""]), encoding="utf-8")


def simulate_measurement(ti2: Path, ti3: Path) -> None:
    import random
    rnd = random.Random(1)
    write_reading(ti2, ti3, lambda n, rgb: tuple(v + rnd.gauss(0, 0.15) for v in printed_lab(rgb)))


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


def make_profile() -> None:
    """The reading and the profile of the chart the app made (`_make`)."""
    from core.file_manager import Project
    ti2 = Path(Project.load(STAGE / NAME).current_run().chart_ti2)
    simulate_measurement(ti2, ti2.with_suffix(".ti3"))
    subprocess.run([str(ARGYLL / "colprof"), "-v0", "-qm", "-D" + NAME.replace("-", " "),
                    ti2.stem], cwd=ti2.parent, check=True, timeout=1800)


#: The simulated later checks of the finished profile: when, and how far the printer drifted.
CHECKS = (("2026-06-12", 0.0), ("2026-07-10", 0.2), ("2026-08-14", 0.4), ("2026-09-11", 0.6),
          ("2026-10-16", 0.9), ("2026-11-13", 1.3), ("2026-12-11", 0.2))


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
    ti2 = home / f"{stem}.ti2"
    col, rows = chart_rows(ti2)
    icc = Path(run.built_profile_icc())
    aims = [xyz_to_lab(_bradford_d65_to_d50(*(float(row[col[c]]) / 100
                                              for c in ("XYZ_X", "XYZ_Y", "XYZ_Z"))))
            for row in rows]
    sent = subprocess.run([str(ARGYLL / "xicclu"), "-v0", "-fb", "-ir", "-pl", str(icc)],
                          input="\n".join(" ".join(f"{v:.5f}" for v in aim) for aim in aims) + "\n",
                          capture_output=True, encoding="utf-8", check=True, timeout=600).stdout
    sent = [[100 * float(v) for v in line.split()[:3]] for line in sent.splitlines() if line.strip()]
    assert len(sent) == len(rows)
    for day, drift in CHECKS:
        rnd = random.Random(day)

        def printed(n, _rgb, rnd=rnd, drift=drift):
            light, a, b = (v + rnd.gauss(0, 0.15) for v in printed_lab(sent[n]))
            return light - drift * light / 100, a, b + drift
        check = run.verification(f"{day}_100000")
        check.ensure_dir()
        target = Path(check.measurement_ti3)
        write_reading(ti2, target, printed)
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
    im = _to_srgb(Image.open(path))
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
    if "table" in part:
        from workflow.i1io import support
        support.set_enabled_for_this_process(True)
    # before the window exists, which reads these once: more room for the chart itself
    from core.settings import AppSettings
    before = AppSettings()
    for key, value in (("hide_log_output", True), ("margin_inspector_show", False),
                       ("layout_info_show", False), ("margin_violation_notify", False),
                       ("show_location_being_edited", False),
                       ("measure_preview_legend", True)):
        before.set(key, value)
    if part == "site":            # the landing page shows ChromIQ's own print options
        before.set("use_native_print_dialog", False)
    if part in ("main", "site"):
        before.set("chartread_engine", "chromiq")
        _replay_reader(box)
    from userdrive import Drive
    d = Drive(box, appearance=theme, size=(1500, 1000), time_limit_s=900)
    d.shots = out / "pictures"
    d.shots.mkdir(exist_ok=True)
    d.work = STAGE
    d.settings.set("custom_output_path", str(STAGE))
    d.settings.set("sound_enabled", False)
    d.settings.set("show_welcome_dialog", False)
    d.settings.set("check_updates_on_startup", False)
    if "table" in part:
        d.settings.set("i1io_support_beta", True)
    from core import argyll_runner
    real_run = argyll_runner.ArgyllRunner.run

    def guarded(self, tool, args, cwd, *a, **k):
        # the app's reading engine may run with a simulated instrument, never with a real one
        if (Path(str(tool)).name.split(".")[0] in _INSTRUMENT_TOOLS
                and "--replay" not in [str(v) for v in args]):
            d.note(f"refused {tool}")
            return None
        return real_run(self, tool, args, cwd, *a, **k)
    argyll_runner.ArgyllRunner.run = guarded

    def picture(widget, name):
        if d.shot(widget, f"{name}-{theme}"):
            save_smaller(d.shots / f"{name}-{theme}.png")

    return d.run(lambda drive: SCRIPTS[part](drive, picture))


def _idle(d, limit_s=300):
    end = time.monotonic() + limit_s
    calm = 0
    while time.monotonic() < end and calm < 5:
        calm = 0 if d.win._runner.is_running else calm + 1
        yield 200


def _open(d, name):
    d.open_project(name)
    yield 1500


def _wait_for(d, cls_name):
    for _ in range(150):
        yield 200
        w = d.top_dialog(cls_name)
        if w is not None:
            return w
    raise AssertionError(f"{cls_name} never opened")


def _guided_chart(d, name, instrument=None):
    """What a user does: a new project, Guided with its default settings, Generate Chart."""
    from core.file_manager import Project
    Project.create(STAGE / name, name)
    yield from _open(d, name)
    tc = d.win._tab_chart
    d.goto_tab("chart")
    tc._switch_mode("guided")
    yield 1000
    if instrument is not None:
        combo = tc._instr_combo
        combo.setCurrentIndex(combo.findData(instrument))
        combo.activated.emit(combo.currentIndex())
        yield 1000
    d.later(tc._generate_btn.click)
    yield 3000
    yield from _idle(d)
    yield 2000
    _note_recipe(d, name)


def _note_recipe(d, name):
    """What the app stored for the chart, beside a fresh default recipe."""
    from core.file_manager import Project
    from workflow.layout_engine.presets import LayoutRecipe, default_recipe
    ti2 = Path(Project.load(STAGE / name).current_run().chart_ti2)
    doc = json.loads(ti2.with_suffix(".channels.json").read_text(encoding="utf-8"))["layout"]
    stored = LayoutRecipe.from_dict(doc["recipe"]).to_dict()
    fresh = default_recipe(stored["instrument"], stored["paper"]).to_dict()
    d.note(f"{name}: {len(chart_rows(ti2)[1])} patches, engine {doc.get('engine')}, "
           f"edge spacers {stored['edge_spacers']}, randomised {stored['randomize']}")
    for key in stored:
        if stored[key] != fresh.get(key):
            d.note(f"   {key}: {stored[key]!r} (fresh default {fresh.get(key)!r})")


def _tick_sets(window, wanted):
    """Tick exactly these colour sets in the patch set generator, with these numbers."""
    from PyQt6.QtWidgets import QCheckBox
    for name, box in list(vars(window).items()):
        if name.startswith("_gen_") and isinstance(box, QCheckBox) and box.isChecked():
            box.setChecked(name == "_gen_unique")
    for name, numbers in wanted.items():
        getattr(window, f"_gen_{name}").setChecked(True)
        for field, value in numbers.items():
            getattr(window, f"_gen_{name}_{field}").setValue(value)


# The first picture's patch set, as ticked in New patch set…; "Fill remaining gaps" does the rest.
TITLE_SET = {"cube": {"n": 7}, "neutral": {"n": 16}, "nearneutral": {"n": 12, "rings": 1, "off": 4}}


def _make(d, picture):
    """The charts of the pictures, made by the app: one in Guided, and the one of the first
    picture from the patch set generator, with randomising off. No picture is taken here."""
    from core.file_manager import Project
    yield from _guided_chart(d, NAME)
    yield from _guided_chart(d, TITLE_NAME)      # its layout is carried over to Manual
    tc = d.win._tab_chart
    tc._switch_mode("manual")
    yield 1500
    tc._manual_layout_panel.randomize_cb.setChecked(False)
    yield 1000
    d.launch_tool("ti2_relayout")
    editor = yield from _wait_for(d, "Ti2RelayoutDialog")
    yield 1500
    d.click(editor, "New patch set…")
    new = yield from _wait_for(d, "_NewChartDialog")
    yield 1000
    new._mode_generate.setChecked(True)
    _tick_sets(new, TITLE_SET)
    new._gen_fill.setChecked(True)
    new._gen_fill_unit_patches.setChecked(True)
    new._gen_fill_to.setValue(484)           # what the page of the Guided chart holds
    yield 3000
    fill = new._built_row_counts["fill"]
    d.note("patch set of the first picture: " + ", ".join(
        f"{name} {getattr(new, f'_gen_{name}_count').text()}" for name in
        (*TITLE_SET, "fill")))
    d.shot(new, "make-new-patch-set")
    d.click(new, "Create", exact=True)
    yield 4000
    grid = editor._grid
    assert grid.count() == 484, f"{grid.count()} patches do not fill the page"
    # the greys and near neutrals to the front: select them and press First
    greys = 16 + 12 * 6
    grid.clearSelection()
    for i in range(484 - fill - greys, 484 - fill):
        grid.item(i).setSelected(True)
    d.click(editor, "First", exact=True)
    yield 1500
    grid.clearSelection()
    yield 3000
    d.shot(editor, "make-editor")
    ti2 = Path(Project.load(STAGE / TITLE_NAME).current_run().chart_ti2)
    before = ti2.stat().st_mtime
    d.later(editor._apply_btn.click)
    asked = False
    for _ in range(300):
        yield 300
        box = d.modal()
        if not asked and box is not None and d.button(box, "Overwrite") is not None:
            d.dog.claim(box)
            asked = d.click(box, "Overwrite")
        if d.top_dialog("Ti2RelayoutDialog") is None and ti2.stat().st_mtime > before:
            break
    else:
        raise AssertionError("the patch set never reached Create Chart")
    yield from _idle(d)
    yield 3000
    _note_recipe(d, TITLE_NAME)
    layout = json.loads(ti2.with_suffix(".channels.json").read_text(encoding="utf-8"))["layout"]
    assert not layout["recipe"]["randomize"], "the first picture's chart is mixed"
    d.shot(d.win, "make-title-chart")


def _make_table(d, picture):
    yield from _guided_chart(d, TABLE_NAME, "IO2")
    d.shot(d.win, "make-table-chart")


def _title(d, picture):
    yield from _open(d, TITLE_NAME)
    d.goto_tab("chart")
    d.win._tab_chart._switch_mode("guided")
    yield 1500
    picture(d.win, "1-create-chart")


def _replay_reader(box: Path) -> None:
    """ArgyllCMS's reader as ChromIQ ships it, with a scripted instrument instead of a real one."""
    wrapper = box / "simulated-reader.sh"
    wrapper.write_text("#!/bin/sh\n"
                       f'exec "{ROOT / "native" / "chromiq-chartread"}" --replay "$CHROMIQ_REPLAY" "$@"\n', encoding="utf-8")
    wrapper.chmod(0o755)
    os.environ["CHROMIQ_CHARTREAD"] = str(wrapper)
    os.environ["CHROMIQ_REPLAY"] = str(box / "readings.txt")


def _measuring(d, ti2: Path, shoot, strips: int = 9):
    """Start a measurement with a simulated i1Pro, read *strips* strips and take the picture
    while it runs; then save and stop."""
    from onscreen_capture import find_button
    head = ti2.read_text(encoding="utf-8")
    assert '"GretagMacbeth i1 Pro"' in head, "chart and instrument must belong together"
    col, rows = chart_rows(ti2)
    by_strip: dict = {}
    for row in rows:
        loc = row[col["SAMPLE_LOC"]].strip('"')
        letter = "".join(c for c in loc if c.isalpha())
        xyz = lab_xyz(printed_lab([float(row[col[c]]) for c in ("RGB_R", "RGB_G", "RGB_B")]))
        by_strip.setdefault(letter, []).append((int(loc[len(letter):]), xyz))
    names = sorted(by_strip, key=lambda q: (len(q), q))
    text = [f"PATCHES {max(len(v) for v in by_strip.values())}"]
    for name in names:
        text.append(f"STRIP {name}")
        text += [" ".join(f"{v:.4f}" for v in xyz) for _n, xyz in sorted(by_strip[name])]
    Path(os.environ["CHROMIQ_REPLAY"]).write_text("\n".join(text) + "\n", encoding="utf-8")

    mt = d.win._tab_measure
    manager = mt._manager
    events: list = []
    old_line = manager._handle_engine_line

    def line(raw, *a, **k):
        try:
            event = json.loads(raw)
            if isinstance(event, dict):
                events.append(event.get("event"))
        except ValueError:
            pass
        return old_line(raw, *a, **k)
    manager._handle_engine_line = line

    def answer(*wanted):
        box = d.modal()
        if box is None or not box.isVisible():
            return False
        d.dog.claim(box)
        d.note(f"window {box.windowTitle()!r}")
        button = next((b for b in (find_button(box, w, exact=False) for w in wanted) if b), None)
        d.later(button.click if button else box.reject)
        return True

    d.later(mt._start_btn.click)
    end = time.monotonic() + 90
    while "strip_ready" not in events:
        assert time.monotonic() < end, "the measurement never asked for a strip"
        yield 800
        answer("Start Calibration", "Start Measurement", "Continue", "OK", "Yes")
    yield 1500
    times = (5.2, 4.6, 5.6, 4.9, 4.3, 5.4, 4.8, 6.0, 5.1)
    for i in range(strips):
        seen = events.count("strip_read")
        manager.scan_started.emit()
        manager.scan_ready.emit()
        yield int(times[i % len(times)] * 1000)
        manager._runner.write_stdin(json.dumps({"cmd": "swipe"}) + "\n")
        end = time.monotonic() + 30
        while events.count("strip_read") == seen:
            assert time.monotonic() < end, f"strip {names[i]} was never read"
            yield 100
        yield 500
        if answer("Use Anyway", "Keep it", "Continue", "OK"):
            yield 700
    yield 2500
    assert d.modal() is None, "a window lies over the measurement"
    d.note(f"photographing after {strips} of {len(names)} strips")
    shoot()
    d.later(mt._stop_btn.click)
    for _ in range(60):
        yield 700
        if not answer("Save and stop", "Save & Quit", "Save", "Close", "OK") \
                and not manager._runner.is_running:
            break
    manager._handle_engine_line = old_line
    yield 1500


def _site(d, picture):
    """The landing page's pictures: the window without a title bar, 1728 x 1080."""
    from PyQt6.QtCore import Qt
    from core.file_manager import Project
    from PIL import Image
    theme = d.settings.get("appearance", "")
    out = d.shots.parent / "landing"
    out.mkdir(exist_ok=True)
    d.win.setWindowFlags(d.win.windowFlags() | Qt.WindowType.FramelessWindowHint)
    d.win.resize(1728, 1080)
    d.win.show()
    focus = getattr(d.app, "_chromiq_focus_give_back", None)
    if focus is not None:
        focus.give_back()
    yield 2000
    d.note(f"window {d.win.width()} x {d.win.height()}")

    def shoot(name):
        if d.shot(d.win, f"site-{name}"):
            im = Image.open(d.shots / f"site-{name}.png")
            _to_srgb(im).save(out / f"{name}.png", optimize=True)
            (d.shots / f"site-{name}.png").unlink()

    run = Project.load(STAGE / NAME).current_run()
    ti2 = Path(run.chart_ti2)
    ti3, icc = ti2.with_suffix(".ti3"), ti2.with_suffix(".icc")
    if theme == "dark":            # the finished steps, while the profile is there
        yield from _open(d, NAME)
        d.goto_tab("profile")
        yield 2500
        shoot("07-build-profile-guided-dark")
        d.goto_tab("check")
        ck = d.win._tab_check
        ck.set_paths(ti3, icc, propagate=False)
        gp = ck._gamut_panel
        yield 800
        gp.set_icc_path(icc)
        other = ARGYLL.parent / "ref" / "sRGB.icm"
        gp._compare_path = other
        gp._compare_edit.setText(str(other))
        gp._on_run()
        yield 1500
        yield from _idle(d)
        yield 5000
        view = getattr(gp, "_web_view", None)
        if view is not None:
            size = view.size()
            view.resize(size.width() - 2, size.height())
            yield 400
            view.resize(size)
        yield 600
        gp._on_reset_view()
        yield 2500
        shoot("13-gamut-compare-dark")
    for f in (ti3, icc):
        if f.exists():
            f.rename(STAGE / f"later{f.suffix}")
    yield from _open(d, NAME)
    d.goto_tab("chart")
    tc = d.win._tab_chart
    d.goto_tab("chart")
    tc._switch_mode("guided")
    yield 2000
    shoot(f"01-create-chart-guided-{theme}")
    if theme == "dark":
        tc._switch_mode("manual")
        yield 2500
        shoot("02-create-chart-manual-dark")
        d.goto_tab("print")
        yield 2500
        tp = d.win._tab_print
        combo = tp._printer_combo
        # the first of these queues that exists; both are printers the app is used with
        row = next((i for name in ("ET_8550", "PRO_300") for i in range(combo.count())
                    if name in combo.itemText(i).replace("-", "_").replace(" ", "_")), -1)
        if row >= 0 and combo.isVisible():
            combo.setCurrentIndex(row)
            combo.activated.emit(row)
            yield 3000
            d.note(f"printer: {combo.itemText(row)}")
            shoot("04-print-chart-postscript-dark")
        else:
            d.note(f"no known queue among {combo.count()} printers: print tab not taken")
        d.goto_tab("measure")
        yield 1500
        yield from _measuring(d, ti2, lambda: shoot("06b-measure-overlay-dark"))
    for f in (ti3, icc):
        kept = STAGE / f"later{f.suffix}"
        if kept.exists():
            kept.replace(f)


def _to_srgb(im):
    """The capture is in the display's colours: convert to sRGB and drop the profile."""
    import io
    from PIL import Image, ImageCms
    rgb = im.convert("RGB")
    icc = im.info.get("icc_profile")
    if icc:
        rgb = ImageCms.profileToProfile(
            rgb, ImageCms.ImageCmsProfile(io.BytesIO(icc)), ImageCms.createProfile("sRGB"),
            renderingIntent=1, outputMode="RGB", flags=ImageCms.Flags.BLACKPOINTCOMPENSATION)
    return Image.frombytes("RGB", rgb.size, rgb.tobytes())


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
    # Step 3 while it runs: the box, measured strips, the reading times.
    for f in (ti3, icc):
        kept = STAGE / f"later{f.suffix}"
        if f.exists():
            f.rename(kept)
    d.goto_tab("measure")
    yield 1500
    yield from _measuring(d, ti2, lambda: picture(d.win, "3-measure"))
    for f in (ti3, icc):
        ti = STAGE / f"later{f.suffix}"
        if ti.exists():
            ti.replace(f)
    if neutral:
        return
    yield from _open(d, NAME)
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
    for place in (126, 127, 128):  # with patches selected, so that the tools are active
        dlg._grid.item(place).setSelected(True)
    yield 500
    picture(dlg, "6-patch-set-editor")
    dark = d.shots / "6-patch-set-editor-dark.png"
    if dark.exists():              # the landing page's one: the same, without the title bar
        from PIL import Image
        out = d.shots.parent / "landing"
        out.mkdir(exist_ok=True)
        with Image.open(dark) as im:
            bar = im.height - round(im.width * dlg.height() / dlg.width())
            im.crop((0, bar, im.width, im.height)).save(out / dark.name, optimize=True)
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
    fresh = STAGE.with_name(STAGE.name + "-table")               # the chart, not measured yet
    shutil.rmtree(STAGE / TABLE_NAME, ignore_errors=True)
    shutil.copytree(fresh, STAGE / TABLE_NAME)
    yield from _open(d, TABLE_NAME)
    run = Project.load(STAGE / TABLE_NAME).current_run()
    stem = Path(run.chart_ti2).stem
    folder = Path(run.chart_ti2).parent
    sheet = json.loads((folder / f"{stem}.i1io.json").read_text(encoding="utf-8"))
    chart = B.Chart(run, sheet, sorted(folder.glob(f"{stem}*.tif")), [])
    import numpy as np
    lobes = np.array([B.xyz_of(lobe) for lobe in B.LOBES]).T

    class Printed(B.Bed):
        """The sheet on the table, printed by the printer of all the pictures."""
        def true_spectrum(self, x, y):
            seen = self.laid.seen(*self.page_of(x, y))
            if seen is None:
                return super().true_spectrum(x, y)
            rgb = [100 * (12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055)
                   for v in seen]
            much = np.linalg.solve(lobes, np.array(lab_xyz(printed_lab(rgb))))
            return [float(v) for v in np.maximum(0.001, much @ B.LOBES)]
    sim = B.bed_window_sim(chart, Printed(chart.laid(0)), press=False, delay_s=0.02)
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
    # every reading has to be the colour printed at ITS place
    from workflow.measurement_report import parse_ti3, xyz_to_lab
    col, rows = chart_rows(Path(run.chart_ti2))
    want = {row[col["SAMPLE_LOC"]].strip('"'): printed_lab([float(row[col[c]]) for c in
                                                         ("RGB_R", "RGB_G", "RGB_B")])
            for row in rows}
    got = parse_ti3(Path(run.chart_ti2).with_suffix(".ti3"))
    off = sorted(sum((a - b) ** 2 for a, b in zip(want[loc], xyz_to_lab(tuple(v / 100 for v in xyz)))) ** 0.5
                 for loc, xyz in zip(got.sample_locs, got.xyz))
    d.note(f"readings at their own places: {len(off)}, difference from the printed colour "
           f"median {off[len(off) // 2]:.2f}, largest {off[-1]:.2f}")


#: What each run of the app does; scripts/capture_guide_shots.py adds its own.
SCRIPTS = {"site": _site, "title": _title, "main": _main_tabs, "report": _report, "table": _table, "charts": _charts,
           "make": _make, "make-table": _make_table}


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
    ap.add_argument("--only", choices=("title", "main", "site", "charts", "report", "table"), action="append")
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
    parts = a.only or ["title", "main", "site", "charts", "report", "table"]
    jobs = [(p, t) for p in parts for t in (a.theme or ["light", "dark"])]
    if "main" in parts and not a.theme:
        jobs.append(("main", "neutral"))       # one picture only, see _main_tabs
    worst = 0
    try:
        made = ["make"] if parts != ["table"] else []
        for part in made + (["make-table"] if "table" in parts else []):
            if not wait_until_idle(a.idle):
                sys.exit("the computer was in use all the time; nothing was opened")
            rc = subprocess.run([sys.executable, str(Path(__file__).resolve()), str(out),
                                 "--worker", part, "light"], cwd=str(ROOT)).returncode
            print(f"== {part}: {rc}", flush=True)
            if rc:
                return rc
        if made and parts != ["title"]:
            sys.path.insert(0, str(ROOT))
            make_profile()
        if "table" in parts:
            (STAGE / TABLE_NAME).rename(STAGE.with_name(STAGE.name + "-table"))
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
        shutil.rmtree(STAGE.with_name(STAGE.name + "-table"), ignore_errors=True)
    print(f"pictures: {out / 'pictures'}")
    return worst


if __name__ == "__main__":
    sys.exit(main())
