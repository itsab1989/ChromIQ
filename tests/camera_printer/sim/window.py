"""Drive the real scanner and camera window through the camera printer
Beta's two steps, offscreen, with a real ArgyllRunner (the suite's Argyll).

Only what a user does: pick the chart, the scenario, the light, a photo and
its corners (the grid the user would drag), a white sheet, press the button,
and wait until the window and the runner are idle."""
from __future__ import annotations

import time
from pathlib import Path

from PyQt6.QtWidgets import QApplication


def pump(cond, limit: float = 600.0) -> bool:
    app = QApplication.instance()
    t = time.monotonic()
    while not cond():
        if time.monotonic() - t > limit:
            return False
        app.processEvents()
        time.sleep(0.02)
    app.processEvents()
    return True


def idle(d, runner, quiet_s: float = 2.0):
    """True once the window is not busy and the runner has run nothing for
    *quiet_s* (the window chains its jobs through queued calls)."""
    since = [None]

    def cond():
        if d._busy or runner.is_running:
            since[0] = None
            return False
        since[0] = since[0] or time.monotonic()
        return time.monotonic() - since[0] > quiet_s
    return cond


def load_photo(d, path: Path, corners) -> dict:
    d._use_scan(str(path))
    assert pump(lambda: d._cur_shot().get("path") is not None
                and not d._raw_reading(), 300), "the raw photo was not read"
    shot = d._cur_shot()
    shot["corners"] = [tuple(map(float, c)) for c in corners]
    d._marquee.set_corners(shot["corners"])
    shot["corners_size"] = d._marquee.image_size()
    return shot


def white_sheet(d, path: Path) -> None:
    from workflow import fall_off
    d._fall_off.setCurrentIndex(d._fall_off.findData(fall_off.SHEET))
    d._fall_off_sheet_tif = None
    d._fall_off_sheet.setText(str(path))
    d._start_sheet_raw_read(Path(path))
    assert pump(lambda: d._fall_off_sheet_tif is not None, 300), \
        "the white sheet was not read"


def no_fall_off(d) -> None:
    from workflow import fall_off
    d._fall_off.setCurrentIndex(d._fall_off.findData(fall_off.OFF))


def choose(d, chart: Path, scenario: str, light: "str | None" = None) -> None:
    """The scenario first, then the chart, as a user browses it: a CMYK
    chart's .ti2 cannot be read in the scanner scenario the window opens in."""
    app = QApplication.instance()
    d._select_scenario(scenario)
    app.processEvents()
    d._set_chart(Path(chart))
    app.processEvents()
    d._sync_camera_ui()
    app.processEvents()
    if light is not None:
        d._light.setCurrentIndex(d._light.findData(light))


def from_bar(d, run_dir: Path, scenario: str,
             light: "str | None" = None) -> None:
    """The run on the target bar, then the scenario: the window fills the
    chart field itself (a fresh window, as Tools opens it)."""
    from core.file_manager import Run
    app = QApplication.instance()
    d._ti3_field.clear()
    d._ti3 = None
    d.use_bar_run(Run.for_dir(Path(run_dir)))
    app.processEvents()
    d._select_scenario(scenario)
    app.processEvents()
    d._sync_camera_ui()
    app.processEvents()
    if light is not None:
        d._light.setCurrentIndex(d._light.findData(light))


def press(d, runner, limit: float = 900.0) -> str:
    """Press the window's build button; the log it wrote."""
    d._log.clear()
    # the button is greyed while the photo's lens is looked up: a user
    # presses it after that (a press during it would see the look-up end
    # the build's busy state, and the build look finished)
    busy = getattr(d, "_lens_busy", None)
    if busy is not None:
        assert pump(lambda: not busy(), 300), "the lens look-up did not end"
    assert d._can_run(), "the button is not ready"
    d._on_run_clicked()
    assert pump(idle(d, runner), limit), "the window did not finish"
    return d._log.toPlainText()
