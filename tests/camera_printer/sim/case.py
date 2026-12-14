"""One simulated case of the camera printer Beta, driven through the real
window: a project, a camera, the photos, step 1 and step 2, and the scores
against the simulated truth. Used by the ``test_camera_printer_sim_*`` files.
"""
from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PyQt6.QtWidgets import QApplication

from . import chart as C
from . import project as P
from . import render as R
from . import spectra as SP
from . import window as W
from .printer import Printer

#: a sharp, even grid of RGB values for the round trip (the study's GRID9)
GRID = np.array([(r, g, b) for r in np.linspace(0, 1, 9)
                 for g in np.linspace(0, 1, 9)
                 for b in np.linspace(0, 1, 9)])

EXIF = {"exposure_s": 1 / 60, "f_number": 8, "iso": 100, "focal_mm": 100,
        "lens": "Sim 100mm Macro"}


def fired(log: str, message, **values) -> bool:
    """The message's title is in the window's log (its fixed beginning,
    for a title with values in it)."""
    title = message.render(**values)[0] if values else message.title
    head = title.split("{")[0].strip()
    return bool(head) and head in log


def score(measured: Path, truth: Path) -> "tuple[float, float, int]":
    from workflow.camera_printer import accuracy as A
    from workflow.camera_printer import values as V
    cols = ("XYZ_X", "XYZ_Y", "XYZ_Z")
    a = V.read_ti3_columns(measured, cols)
    b = V.read_ti3_columns(truth, cols)
    ids = [i for i in a if i in b]
    d = A.de2000(A.xyz_to_lab(np.array([a[i] for i in ids])),
                 A.xyz_to_lab(np.array([b[i] for i in ids])))
    return float(d.mean()), float(np.percentile(d, 95)), len(ids)


def _tool(name: str) -> str:
    from tests.argyll_env import suite_bin
    return str(suite_bin() / name)


def printer_profile(ti3: Path, quality: str = "h") -> Path:
    """colprof as Build Profile runs it for an RGB printer, at -qh (the
    study's quality: at -qm a profile's own round trip is already 0.8)."""
    work = ti3.parent / f"pp-{ti3.stem}"
    work.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ti3, work / "m.ti3")
    subprocess.run([_tool("colprof"), "-v0", f"-q{quality}", "m"], cwd=work,
                   check=True, timeout=600, capture_output=True)
    return work / "m.icc"


def _xicclu(icc: Path, rows: np.ndarray, flags) -> np.ndarray:
    text = "\n".join(" ".join(f"{v:.6f}" for v in r) for r in rows) + "\n"
    out = subprocess.run([_tool("xicclu"), "-v0", *flags, str(icc)],
                         input=text, capture_output=True, text=True,
                         encoding="utf-8",
                         check=True, timeout=300).stdout
    return np.array([[float(x) for x in ln.split()]
                     for ln in out.strip().splitlines()])


def round_trip(candidate: Path, truth: Path) -> "tuple[float, float]":
    """Lab the true printer gives for what the candidate profile asks for,
    against the Lab the true profile meant (the study's round trip)."""
    from workflow.camera_printer import accuracy as A
    target = _xicclu(truth, GRID, ["-ff", "-ir", "-pl"])
    dev = _xicclu(candidate, target, ["-fb", "-ir", "-pl"])
    back = _xicclu(truth, dev, ["-ff", "-ir", "-pl"])
    d = A.de2000(back, target)
    return float(d.mean()), float(np.percentile(d, 95))


@dataclass
class Case:
    root: Path
    printer: Printer
    camera: np.ndarray
    light: str = "D50"
    light_choice: str = "daylight"
    ref_patches: int = 200
    tgt_patches: int = 400
    fall_off: float = 0.0
    sheet: bool = False
    verification: bool = False
    sim: "P.Sim | None" = None
    dlg: object = None
    runner: object = None
    logs: dict = field(default_factory=dict)
    asked: list = field(default_factory=list)
    more_pages: list = field(default_factory=list)
    #: what every photo of this case shares (a Shot field: value)
    shot_defaults: dict = field(default_factory=dict)
    #: None: the window's own quality (High for the camera reference);
    #: "l" for the fast tests (a user's choice in the Quality row)
    quality: "str | None" = None
    #: step 2 starts from the run on the target bar (use_bar_run), as a
    #: user does, instead of browsing the chart
    via_bar: bool = False

    # ------------------------------------------------------------ set-up
    def open(self, settings) -> "Case":
        from core.argyll_runner import ArgyllRunner
        from ui.dialogs.scanin_dialog import ScannerProfileDialog
        self.sim = P.make_project(self.root, self.printer,
                                  ref_patches=self.ref_patches,
                                  tgt_patches=self.tgt_patches)
        if self.verification:
            C.write_measurement(self.sim.ref, self.printer, verification=True)
        self.runner = ArgyllRunner(settings)
        self.dlg = ScannerProfileDialog(self.runner, settings)
        # a run that already holds a measurement is asked first: these
        # cases take the camera's (the question itself is tested apart)
        self.dlg._ask_replace_run_measurement = lambda *a, **k: True
        # a read finding is asked before the build (a modal box): these
        # cases build anyway, and keep what was asked
        self.asked = []
        dlg = self.dlg
        self.dlg._confirm_despite_read_findings = lambda: (
            self.asked.append(list(dlg._read_findings)) or True)
        return self

    def close(self) -> None:
        if self.dlg is not None:
            # No lens job may be running when the window is deleted: a
            # QThread destroyed while the lens worker loads Lensfun aborts
            # the process (a 4.3.105 bug, fixed on its own branch). Wait
            # for it rather than hide it.
            busy = getattr(self.dlg, "_lens_busy", None)
            if busy is not None:
                W.pump(lambda: not busy(), 120)
            self.dlg.close()
            self.dlg.deleteLater()
            self.dlg = None

    def shot(self, **kw) -> R.Shot:
        base = dict(camera=self.camera, light=self.light,
                    falloff=self.fall_off)
        base.update(self.shot_defaults)
        base.update(kw)
        return R.Shot(**base)

    def photos(self, chart: C.Chart, name: str, shot: R.Shot, *,
               exif=None, model="Camera A"):
        """Page 1's photo, its corners and the white sheet; the photos of
        any further page are in ``self.more_pages`` [(photo, corners)]."""
        out = self.root / "photos" / f"{name}.dng"
        ph, corners = P.photo(chart, self.printer, shot, out,
                              exif=exif or EXIF, model=model)
        self.more_pages = [
            P.photo(chart, self.printer, shot,
                    out.with_name(f"{name}-p{i + 1}.dng"),
                    exif=exif or EXIF, model=model, page=i)
            for i in range(1, len(chart.tifs()))]
        sheet = P.white_sheet(chart, self.printer, shot,
                              out.with_name(f"{name}-sheet.dng"),
                              exif=exif or EXIF, model=model)
        return ph, corners, sheet

    # ------------------------------------------------------------- steps
    def step1(self) -> str:
        from ui.dialogs import scanner_colprof as sc
        d = self.dlg
        W.choose(d, self.sim.ref.ti3, sc.SCENARIO_CAMERA_INSTRUMENT,
                 self.light_choice)
        self._quality()
        ph, corners, sheet = self.photos(self.sim.ref, "ref", self.shot())
        W.load_photo(d, ph, corners)
        self._load_more_pages()
        if self.sheet:
            W.white_sheet(d, sheet)
        else:
            W.no_fall_off(d)
        log = W.press(d, self.runner)
        self.logs["step1"] = log
        return log

    def step2(self, *, chart: "C.Chart | None" = None, name="tgt",
              shot: "R.Shot | None" = None, sheet: "bool | None" = None,
              exif=None, model="Camera A", light_choice=None,
              printer: "Printer | None" = None) -> str:
        from ui.dialogs import scanner_colprof as sc
        d = self.dlg
        chart = chart or self.sim.tgt
        if self.via_bar:
            W.from_bar(d, chart.folder, sc.SCENARIO_CAMERA_PRINTER,
                       light_choice or self.light_choice)
        else:
            W.choose(d, chart.ti2, sc.SCENARIO_CAMERA_PRINTER,
                     light_choice or self.light_choice)
        self._quality()
        keep, self.printer = self.printer, printer or self.printer
        try:
            ph, corners, sh = self.photos(chart, name,
                                          shot or self.shot(seed=5),
                                          exif=exif, model=model)
        finally:
            self.printer = keep
        W.load_photo(d, ph, corners)
        self._load_more_pages()
        if self.sheet if sheet is None else sheet:
            W.white_sheet(d, sh)
        else:
            W.no_fall_off(d)
        log = W.press(d, self.runner)
        self.logs[name] = log
        return log

    def _load_more_pages(self) -> None:
        """Each further page's photo on its own page of the window, then
        back to page 1 (the white sheet row is the window's, not a page's)."""
        if not self.more_pages:
            return
        d = self.dlg
        for i, (ph, corners) in enumerate(self.more_pages, start=1):
            d._page_combo.setCurrentIndex(i)
            QApplication.instance().processEvents()
            W.load_photo(d, ph, corners)
        d._page_combo.setCurrentIndex(0)
        QApplication.instance().processEvents()

    def _quality(self) -> None:
        if self.quality is not None:
            pq = self.dlg._pq
            pq.setCurrentIndex(pq.findData(self.quality))

    def ti3_of(self, n: int) -> Path:
        return self.sim.run(n) / f"{self.sim.name}.ti3"

    def truth(self, chart: "C.Chart | None" = None,
              printer: "Printer | None" = None) -> Path:
        chart = chart or self.sim.tgt
        out = self.root / "truth" / f"{chart.folder.name}.ti3"
        out.parent.mkdir(parents=True, exist_ok=True)
        if not out.is_file():
            C.write_measurement(chart, printer or self.printer, out)
        return out


def open_case(root: Path, *, step1: bool = True, **kw):
    """A module fixture's body: the Beta on (the frame Beta off), a Case
    with the suite's Argyll, step 1 done. Yields the Case; closes it."""
    from core.settings import AppSettings
    from tests.argyll_env import suite_bin
    from workflow.camera_frame import support as frame
    from workflow.camera_printer import support
    support.set_enabled_for_this_process(True)
    frame.set_enabled_for_this_process(False)
    st = AppSettings()
    st.set("argyll_bin_path", str(suite_bin()))
    kw.setdefault("printer", Printer("RGB"))
    kw.setdefault("camera", SP.CAMERAS["gauss-a"])
    c = Case(root, **kw).open(st)
    try:
        if step1:
            c.step1()
        yield c
    finally:
        c.close()
        support.set_enabled_for_this_process(None)
        frame.set_enabled_for_this_process(None)
