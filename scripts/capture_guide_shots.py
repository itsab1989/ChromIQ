#!/usr/bin/env python3
"""Take the pictures of docs/guides/printer-profile.md and docs/guides/features.md, and the README's close-ups.

    python scripts/capture_guide_shots.py <NEW folder>
    python scripts/capture_guide_shots.py <NEW folder> --only session --theme light

It works like ``scripts/capture_readme_shots.py`` and uses its charts, its one made-up printer and its
safeguards. The measuring windows are the real ones too: the app runs its own reading engine, and the
engine reads from a simulated instrument (``chromiq-chartread --replay``). No instrument and no printer
is touched.

A picture is replaced when what it shows has changed: a value, an outline, a text, a button. Another
version number in the window is no reason to replace it.
"""
from __future__ import annotations

import argparse
import os
import random
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_readme_shots as base
from capture_readme_shots import NAME, STAGE, _guided_chart, _idle, _open, chart_rows, lab_xyz, printed_lab

MUNKI_NAME = "Photo-Printer-Matte-Paper"
SMUDGED = "H5"                  # the damaged patch of the "smudged" part


def replay_file(ti2: Path, out: Path, smudged: str = "") -> None:
    """What the simulated instrument reads from the sheet; the patch *smudged* is damaged."""
    col, rows = chart_rows(ti2)
    rnd = random.Random(1)
    strips: dict = {}
    for row in rows:
        loc = row[col["SAMPLE_LOC"]].strip('"')
        strip = re.match(r"[A-Z]+", loc).group(0)
        rgb = [float(row[col[c]]) for c in ("RGB_R", "RGB_G", "RGB_B")]
        lab = [v + rnd.gauss(0, 0.15) for v in printed_lab(rgb)]
        if loc == smudged:
            # The same distance for every colour: the chart is mixed differently each time, and a
            # smudge in proportion to the lightness was too small to be marked on a dark patch.
            lab = [lab[0] + (-18 if lab[0] > 50 else 18), lab[1] + 8, lab[2] + 9]
        strips.setdefault(strip, []).append((int(loc[len(strip):]), lab_xyz(lab)))
    lines = [f"PATCHES {max(len(p) for p in strips.values())}"]
    for strip, patches in strips.items():
        lines.append(f"STRIP {strip}")
        lines += [" ".join(f"{v:.5f}" for v in xyz) for _n, xyz in sorted(patches)]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _modal(d, title, limit_s=30):
    """Wait for the window called *title*; the watchdog leaves it alone."""
    end = time.monotonic() + limit_s
    while time.monotonic() < end:
        w = d.modal()
        if w is not None and w.isVisible() and title in w.windowTitle():
            d.dog.claim(w)
            yield 900
            return w
        yield 150
    w = d.modal()
    raise AssertionError(f"{title!r} never came; on screen: {w and w.windowTitle()!r}")


def _start(d, name, instrument, smudged=""):
    """Start Measurement with the simulated instrument. Gives the list of the engine's events."""
    from core.file_manager import Project
    ti2 = Path(Project.load(STAGE / name).current_run().chart_ti2)
    script = d.shots.parent / "replay.txt"
    replay_file(ti2, script, smudged)
    os.environ.update(CHROMIQ_REPLAY=str(script), CHROMIQ_REPLAY_NEEDCAL="1",
                      CHROMIQ_REPLAY_INSTRUMENT=instrument)
    yield from _open(d, name)
    d.goto_tab("measure")
    yield 1500
    mt = d.win._tab_measure
    seen: list = []
    mt._manager.engine_event_seen.connect(seen.append)
    if not mt._overlay_cb.isChecked():
        mt._overlay_cb.setChecked(True)
    d.later(mt._start_btn.click)
    return ti2, seen


def _swipe(d, seen, **how):
    """One strip. Waits until the engine asks for the next one, or a window opens."""
    before = len(seen)
    mt = d.win._tab_measure
    if not how:                     # a hand takes a few seconds for a strip, never the same twice
        mt._manager.scan_started.emit()
        mt._manager.scan_ready.emit()
        mt._scan_started_at = time.monotonic() - 4.4 - .3 * (before * 7 % 5)
        mt._measure_started_at -= 9     # …and the way to the next one, so that the total fits the strips
    mt._manager.send_command({"cmd": "swipe", **how})
    for _ in range(100):
        yield 60
        if d.modal() is not None or "strip_ready" in seen[before:]:
            return


def _session(d, picture):
    """The whole way from Start Measurement to the check, with every window a first-timer meets."""
    yield from _journey(d, picture, "")


def _smudged(d, picture):
    """The same with one damaged patch: its red outline, and the check that names its strip."""
    yield from _journey(d, picture, SMUDGED)


def _journey(d, picture, smudged):
    clean = not smudged
    _ti2, seen = yield from _start(d, NAME, "i1pro2", smudged)
    mt = d.win._tab_measure
    w = yield from _modal(d, "Calibration Required")
    if clean:
        picture(w, "calibration-i1pro")
    d.click(w, "Start Calibration")
    w = yield from _modal(d, "Calibration Complete")
    if clean:
        picture(w, "ready-i1pro")
    d.later(w.accept)
    yield 1500
    done = 0
    while not (d.modal() is not None and "All Strips Read" in d.modal().windowTitle()):
        done += 1
        assert done < 60, seen[-10:]
        if done == 9 and clean:
            yield from _swipe(d, seen, fault="misread", reason="Too many patches")
            w = yield from _modal(d, "Strip Read Failed")
            picture(w, "strip-read-failed")
            d.click(w, "Retry")
            yield 1200
        yield from _swipe(d, seen)
        if done == 13 and clean:
            yield 2500
            picture(d.win, "measuring")
        yield 200
    w = yield from _modal(d, "All Strips Read")
    if clean:
        picture(w, "all-strips-read")
    d.note(f"{done} strips read; events {sorted(set(seen))}")
    if smudged:
        pv = mt._preview
        page = pv._current
        box = next(r for r, info in pv._patch_info[page] if str(info.get("loc")) == smudged)
        warn = next(it[3] for it in pv._patch_overlay[page] if it[0] == box)
        assert warn is True, f"{smudged} has no red outline: {warn!r}"
        yield from _close_up(d, picture, "red-outline", smudged, (120, 70, 260, 170), 3, card=False)
    d.click(w, "Go to Build Profile Tab")
    yield 4000
    yield from _idle(d)
    pt = d.win._tab_profile
    if clean:
        picture(d.win, "build-profile")
    d.later(pt._build_btn.click)
    w = yield from _modal(d, "Profile Built", 600)
    if clean:
        picture(w, "profile-built")
    d.click(w, "Check Profile Quality")
    yield 2500
    ck = d.win._tab_check
    d.later(ck._run_btn.click)
    w = yield from _modal(d, "Profile Quality Assessment", 120)
    picture(w, "check-result" if clean else "check-result-smudged")
    d.later(w.reject)
    yield 1000


def _munki(d, picture):
    """What is different with a ColorMunki: the two windows with its dial."""
    yield from _start(d, MUNKI_NAME, "colormunki")
    w = yield from _modal(d, "Calibration Required")
    picture(w, "calibration-colormunki")
    d.click(w, "Start Calibration")
    w = yield from _modal(d, "Calibration Complete")
    picture(w, "ready-colormunki")
    d.later(w.accept)
    yield 1500
    d.win._runner.abort()                      # the simulated instrument needs no goodbye
    yield 2500


def _crop(d, name, box, scale=None):
    """Keep only *box* (left, top, width, height in points of the window) of the picture just taken."""
    from PIL import Image
    path = d.shots / f"{name}.png"
    im = Image.open(path).convert("RGB")
    k = scale or im.width / d.win.frameGeometry().width()
    left, top, width, height = box
    im.crop(tuple(round(v * k) for v in (left, top, left + width, top + height))).save(path, optimize=True)


def _in_window(d, widget, point=None):
    """A point of *widget* in the picture of the main window (which has the title bar)."""
    from PyQt6.QtCore import QPoint
    spot = widget.mapToGlobal(point or QPoint(0, 0)) - d.win.frameGeometry().topLeft()
    return spot.x(), spot.y()


def _hover(preview, point):
    from PyQt6.QtCore import QEvent, QPointF, Qt
    from PyQt6.QtGui import QMouseEvent
    preview.mouseMoveEvent(QMouseEvent(
        QEvent.Type.MouseMove, QPointF(point), QPointF(preview.mapToGlobal(point)),
        Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))


def _close_up(d, picture, name, loc, box, enlarge=1, card=True):
    """A part of the window at its full resolution: the patch *loc* with the card of its values, which
    appears when the mouse is over it. *box* is what to keep, as (left of, above, width, height) in
    points around the patch. *enlarge*: every dot shown that many times as large. *card*: the values too;
    then the picture is as wide as the card, and ends in the empty line after the paragraph that says
    what the expected colour is, so that no sentence is cut, whatever the card says further down."""
    from PIL import Image
    from PyQt6.QtCore import QPoint
    from PyQt6.QtGui import QFontMetrics
    pv = d.win._tab_measure._preview
    pv.set_show_patch_tile(True)
    rect = next(r for r, info in pv._patch_info[pv._current] if str(info.get("loc")) == loc)
    hits = [QPoint(x, y) for y in range(0, pv.height(), 2) for x in range(0, pv.width(), 2)
            if (px := pv._image_px_at(pv._img_label.mapFrom(pv, QPoint(x, y)))) and rect.contains(*px)]
    at = hits[len(hits) // 2]
    if card:
        _hover(pv, at)
    yield 700
    theme = d.settings.get("appearance", "")
    d.shot(d.win, f"{name}-{theme}")
    x, y = _in_window(d, pv, at)
    left, above, width, height = box
    if card:
        tile = pv._patch_tile
        rows = [text.strip() for _swatch, text in tile._rows]
        gaps = [n for n, text in enumerate(rows) if not text]
        about = next(n for n, text in enumerate(rows) if text.startswith("The expected colour"))
        end = next((n for n in gaps if n > about), len(rows))
        line = QFontMetrics(tile._font).height() + 2      # as the card spaces its rows
        right, bottom = _in_window(
            d, tile, QPoint(tile.width(), min(tile.height() + 14, tile._PAD + end * line + line // 2)))
        above = max(above, y - _in_window(d, tile, QPoint(0, 0))[1] + 12)
        width, height = right + 14 - (x - left), bottom - (y - above)
    _crop(d, f"{name}-{theme}", (x - left, y - above, width, height))
    if enlarge > 1:
        path = d.shots / f"{name}-{theme}.png"
        im = Image.open(path)
        im.resize((im.width * enlarge, im.height * enlarge), Image.LANCZOS).save(path, optimize=True)
    if card:
        pv._hide_patch_tile()


def _clear_patch(pv):
    """A patch for the close-up: light and clearly coloured, so that its two halves differ. Chosen by
    colour, because the chart is mixed differently each time, and near the top of the chart, because
    further down the card opens upwards."""
    near = {f"{strip}{n}" for strip in "CDE" for n in (2, 3, 4)}

    def clear(info):
        rgb = [float(v) for v in info["exp_rgb"][:3]]
        return min(max(rgb) - min(rgb), 90) + min(sum(rgb) / 3, 170)
    return str(max((i for _r, i in pv._patch_info[pv._current] if str(i.get("loc")) in near), key=clear)["loc"])


def _closeup(d, picture):
    """A finished measurement, near enough to see the two halves of every patch. The preview of the
    Measure tab has no zoom, so this is the chart with the largest patches, enlarged."""
    yield from _open(d, MUNKI_NAME)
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
    picture(d.win, "measured-munki")
    yield from _close_up(d, picture, "expected-and-measured", _clear_patch(mt._preview), (110, 40, 440, 260), 2)


def _own_windows():
    import Quartz
    return [w for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionAll, Quartz.kCGNullWindowID)
            if int(w.get("kCGWindowOwnerPID", -1)) == os.getpid()]


def _shot_popup(d, popup, name):
    """An open list has no title bar and no title: find it by its place, and photograph it by its id."""
    from onscreen_capture import _grab_window_id
    g = popup.frameGeometry()

    def off(w):
        b = w["kCGWindowBounds"]
        return (abs(b["X"] + b["Width"] / 2 - g.center().x()) + abs(b["Y"] + b["Height"] / 2 - g.center().y())
                + abs(b["Width"] - g.width()) + abs(b["Height"] - g.height()))
    best = min(_own_windows(), key=off)
    d.note(f"{name}: wanted {g.x()} {g.y()} {g.width()} {g.height()}, found {dict(best['kCGWindowBounds'])}")
    assert off(best) < 120
    assert _grab_window_id(int(best["kCGWindowNumber"]), d.shots / f"{name}.png")
    return best["kCGWindowBounds"]


def _modes(d, picture):
    """Guided beside Manual, the open Run type list, and a verification in Create Chart."""
    theme = d.settings.get("appearance", "")
    yield from _open(d, NAME)
    d.goto_tab("chart")
    tc = d.win._tab_chart
    panel = tc._left_panel
    for mode in ("guided", "manual"):
        tc._switch_mode(mode)
        yield 2500
        d.shot(d.win, f"mode-{mode}-{theme}")
        left, top = _in_window(d, panel)
        _crop(d, f"mode-{mode}-{theme}", (left, top, panel.width(), panel.height()))
    _beside(d, f"guided-and-manual-{theme}", [f"mode-guided-{theme}", f"mode-manual-{theme}"])
    tc._switch_mode("guided")
    yield 800
    combo = d.bar._type_combo
    combo.showPopup()
    yield 900
    popup = combo.view().window()
    d.dog.claim(popup)
    d.shot(d.win, f"run-type-{theme}")
    at = _shot_popup(d, popup, f"popup-{theme}")
    _paste(d, f"run-type-{theme}", f"popup-{theme}", at)
    combo.hidePopup()
    _left, top = _in_window(d, d.bar)
    _crop(d, f"run-type-{theme}", (0, top - 6, 940, 190))
    yield 600
    d.set_bar(run_type="verification")
    d.set_bar(run="run1")
    yield 2500
    assert tc._mode_name() == "gamut", tc._mode_name()
    d.later(tc._generate_btn.click)
    yield 5000
    for _ in range(100):
        box = d.modal()
        if box is None:
            break
        d.note(f"question: {d.modal_text(box)[:200]}")
        yield 500
    yield from _idle(d)
    yield 3000
    picture(d.win, "verification-chart")


def _beside(d, name, parts):
    """Pictures side by side, with nothing between them."""
    from PIL import Image
    ims = [Image.open(d.shots / f"{p}.png").convert("RGBA") for p in parts]
    gap = 40
    both = Image.new("RGBA", (sum(i.width for i in ims) + gap * (len(ims) - 1), max(i.height for i in ims)))
    x = 0
    for im, part in zip(ims, parts):
        im.putalpha(base._rounded(im.size, 18))
        both.paste(im, (x, 0))
        x += im.width + gap
        (d.shots / f"{part}.png").unlink()
    k = base.WIDTH / both.width
    both.resize((base.WIDTH, round(both.height * k)), Image.LANCZOS).save(d.shots / f"{name}.png", optimize=True)


def _paste(d, under, front, bounds):
    """An open list in front of its window, exactly where it is on the screen."""
    from PIL import Image
    path = d.shots / f"{under}.png"
    im = Image.open(path).convert("RGBA")
    k = im.width / d.win.frameGeometry().width()
    corner = d.win.frameGeometry().topLeft()
    top = Image.open(d.shots / f"{front}.png").convert("RGBA")
    im.alpha_composite(top, (round((bounds["X"] - corner.x()) * k), round((bounds["Y"] - corner.y()) * k)))
    im.convert("RGB").save(path)
    (d.shots / f"{front}.png").unlink()


def _features(d, picture):
    """The windows that docs/guides/features.md shows."""
    from core.file_manager import Project
    theme = d.settings.get("appearance", "")
    yield from _open(d, NAME)
    d.goto_tab("chart")
    tc = d.win._tab_chart
    tc._switch_mode("manual")
    yield 1500
    d.later(tc._open_builtin_presets_shown)
    w = yield from _wait_claimed(d, "BuiltinPresetsShownDialog")
    picture(w, "presets-shown")
    w.reject()
    yield 800
    d.set_bar(run_type="verification")
    d.set_bar(run="run1")
    yield 1500
    tc._switch_mode("manual")
    yield 800
    d.later(tc._open_preset_verification_window)
    w = yield from _wait_claimed(d, "PresetVerificationDialog", 6000)
    picture(w, "presets-for-verification")
    w.reject()
    yield 800
    d.set_bar(run_type="profiling")
    d.set_bar(run="run1")
    yield 1000
    from ui.tools_popup import ToolsPopup
    # A popup closes as soon as its program is not the active one, and this one never is (it leaves the
    # keyboard to whoever is typing). The same widget at the same place as an ordinary window stays.
    from PyQt6.QtCore import Qt
    ToolsPopup.activateWindow = lambda self: None
    d.win._open_tools_menu()
    w = d.win.findChildren(ToolsPopup)[-1]
    place = w.geometry()
    w.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint
                     | Qt.WindowType.NoDropShadowWindowHint)
    w.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    w.setGeometry(place)
    w.show()
    d.dog.claim(w)
    yield 800
    d.note(f"Tools menu: {w.isVisible()}, {place}, {w.geometry()}")
    _shot_popup(d, w, f"tools-{theme}")
    w.close()
    yield 800
    d.launch_tool("patch_cube")
    w = yield from _wait_claimed(d, "PatchCubeDialog", 5000)
    picture(w, "patch-distribution")
    w.reject()
    yield 800
    d.launch_tool("ti2_relayout")
    editor = yield from _wait_claimed(d, "Ti2RelayoutDialog", 2500)
    d.click(editor, "New patch set…")
    new = yield from _wait_claimed(d, "_NewChartDialog", 1000)
    new._mode_generate.setChecked(True)
    base._tick_sets(new, base.TITLE_SET)
    new._gen_fill.setChecked(True)
    new._gen_fill_unit_patches.setChecked(True)
    new._gen_fill_to.setValue(484)
    yield 3000
    picture(new, "new-patch-set")
    new.reject()
    yield 800
    editor.reject()
    yield 800
    d.goto_tab("check")
    gp = d.win._tab_check._gamut_panel
    icc = Path(Project.load(STAGE / NAME).current_run().built_profile_icc())
    gp.set_icc_path(icc)
    gp._use_compare(Path(Project.load(STAGE / MUNKI_NAME).current_run().built_profile_icc()))
    gp._on_run()
    yield 3000
    yield from _idle(d)
    yield 3000
    gp._a_opacity_slider.setValue(45)       # the smaller shape is inside the larger one
    gp._opacity_slider.setValue(100)
    before = d.win.size()
    d.win.resize(before.width(), d.win.screen().availableGeometry().height() - 40)
    yield 4000
    gp._on_reset_view()
    yield 2500
    d.shot(d.win, f"two-gamuts-{theme}")
    left, top = _in_window(d, gp)
    bottom = _in_window(d, gp._primary_edit)[1] - 26
    _crop(d, f"two-gamuts-{theme}", (left, top, gp.width(), bottom - top))
    d.win.resize(before)
    yield 800
    d.later(d.win._open_settings)
    w = yield from _wait_claimed(d, "SettingsDialog", 2500)
    picture(w, "preferences")
    _crop(d, f"preferences-{theme}", (0, 0, 1600, 810), 1)
    w.reject()
    yield 800
    d.note(f"features in {theme}: done")


def _wait_claimed(d, cls_name, settle=1500):
    w = yield from base._wait_for(d, cls_name)
    d.dog.claim(w)
    yield settle
    return w


def matte_lab(rgb):
    """A second made-up printer: the same colours on a matte paper, which holds fewer of them."""
    light, a, b = printed_lab(rgb)
    return 14 + 0.86 * (light - 5), a * 0.84, b * 0.85


def finish(name, printed) -> None:
    """The reading and the profile of the chart in project *name*."""
    from core.file_manager import Project
    ti2 = Path(Project.load(STAGE / name).current_run().chart_ti2)
    rnd = random.Random(1)
    base.write_reading(ti2, ti2.with_suffix(".ti3"),
                       lambda n, rgb: tuple(v + rnd.gauss(0, 0.15) for v in printed(rgb)))
    subprocess.run([str(base.ARGYLL / "colprof"), "-v0", "-qm", "-D" + name.replace("-", " "), ti2.stem],
                   cwd=ti2.parent, check=True, timeout=1800)


def _make(d, picture):
    yield from _guided_chart(d, NAME)
    yield from _guided_chart(d, MUNKI_NAME, "CM")


SCRIPTS = {"make-guide": _make, "session": _session, "smudged": _smudged, "munki": _munki,
           "closeup": _closeup, "modes": _modes, "features": _features}
#: These start with a chart that nobody has measured yet.
UNREAD = {"session", "smudged", "munki"}
base.SCRIPTS.update(SCRIPTS)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("folder", type=Path)
    ap.add_argument("--only", action="append", choices=[p for p in SCRIPTS if p != "make-guide"])
    ap.add_argument("--theme", choices=("light", "dark"), action="append")
    ap.add_argument("--idle", type=float, default=10.0,
                    help="open a window only after this many seconds without input (macOS)")
    ap.add_argument("--worker", nargs=2, help=argparse.SUPPRESS)
    a = ap.parse_args()
    out = a.folder.resolve()
    if a.worker:
        return base.worker(out, *a.worker)
    if out.exists() or STAGE.exists():
        sys.exit(f"{out} or {STAGE} exists already")
    (out / "pictures").mkdir(parents=True)
    STAGE.mkdir()
    kept = out / "charts"

    def run(part, theme):
        if not base.wait_until_idle(a.idle):
            sys.exit("the computer was in use all the time; nothing more was opened")
        rc = subprocess.run([sys.executable, str(Path(__file__).resolve()), str(out), "--worker", part, theme],
                            cwd=str(base.ROOT)).returncode
        print(f"== {part} {theme}: {rc}", flush=True)
        return abs(rc)
    worst = 0
    try:
        if run("make-guide", "light"):
            return 1
        unread = out / "unread"
        shutil.copytree(STAGE, unread)
        sys.path.insert(0, str(base.ROOT))
        finish(NAME, printed_lab)
        finish(MUNKI_NAME, matte_lab)
        shutil.copytree(STAGE, kept)
        for part in a.only or [p for p in SCRIPTS if p != "make-guide"]:
            for theme in a.theme or ["light", "dark"]:
                shutil.rmtree(STAGE)                    # every part starts from the untouched charts
                shutil.copytree(unread if part in UNREAD else kept, STAGE)
                worst = max(worst, run(part, theme))
    finally:
        shutil.rmtree(STAGE, ignore_errors=True)
        shutil.rmtree(kept, ignore_errors=True)
        shutil.rmtree(out / "unread", ignore_errors=True)
    print(f"pictures: {out / 'pictures'}")
    return worst


if __name__ == "__main__":
    sys.exit(main())
