"""Opens every window class of ui/ over an off-centre main window and says where each one is.

Run as its own process by ``tests/test_every_window_opens_centred.py``: the suite's own screen is
800 x 800, too small to tell a centred window from one the edge has pushed. Prints one JSON line.
"""
from __future__ import annotations

import importlib
import inspect
import json
import os
import pkgutil
import sys
import time
from pathlib import Path
from types import SimpleNamespace

WORK = Path(sys.argv[1])
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
if not os.environ.get("CHROMIQ_SETTINGS_FILE"):
    raise SystemExit("the test that starts this gives it its own settings file; the real one is never used")

from PyQt6.QtCore import QCoreApplication, QEvent, QPoint, QTimer  # noqa: E402
from PyQt6.QtWidgets import (QApplication, QDialog, QMainWindow,  # noqa: E402
                             QPlainTextEdit, QWidget)

from tests.helpers.window_place_exceptions import NOT_OPENED  # noqa: E402

app = QApplication([])
app.setStyle("Fusion")

import ui  # noqa: E402
from core.argyll_runner import ArgyllRunner  # noqa: E402
from core.settings import AppSettings  # noqa: E402
from ui.light_styles import LIGHT_STYLESHEET  # noqa: E402
from ui.window_place import SETTLE_MS, spot  # noqa: E402

settings = AppSettings()
settings.set("custom_output_path", str(WORK))
runner = ArgyllRunner(settings)
main = QMainWindow()
main.setCentralWidget(QWidget())
main.setStyleSheet(LIGHT_STYLESHEET)


def wait(ms: int) -> None:
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.002)


def place_main(x: int, y: int, w: int = 1000, h: int = 740) -> None:
    main.resize(w, h)
    main.show()
    main.move(x, y)
    wait(30)


def rect(r) -> list:
    return [r.x(), r.y(), r.width(), r.height()]


def judge(dlg, brief: bool = False) -> dict:
    """Where the window is, where the rule wants it, and whether a move by hand holds. *brief*:
    only the first look, which comes before the check that corrects a window that grew."""
    wait(40)
    soon = dlg.frameGeometry()
    at_once = spot(soon.size(), main.frameGeometry(), main.screen().availableGeometry())
    out = {"soon": [soon.x() - at_once.x(), soon.y() - at_once.y()]}
    if brief:
        return dict(out, at=rect(soon), want=[at_once.x(), at_once.y()], stays=True)
    wait(SETTLE_MS + 60)
    frame = dlg.frameGeometry()
    area = main.screen().availableGeometry()
    want = spot(frame.size(), main.frameGeometry(), area)
    dlg.move(frame.topLeft() + QPoint(-37, 23))
    put = dlg.pos()
    wait(SETTLE_MS + 60)
    return dict(out, at=rect(frame), want=[want.x(), want.y()], stays=dlg.pos() == put)


BY_NAME = {"settings": settings, "runner": runner, "bin_dir": WORK, "values": {}, "rows": [],
           "groups": [], "shown": set(), "conditions": None, "name": "chart.cxf",
           "run_ids": ["run1", "run2"], "old_name": "Old", "new_name": "New",
           "old_root": WORK / "Old", "new_root": WORK / "New", "latest": "9.9.9",
           "title": "A title", "body": "A sentence that makes this window grow. " * 20,
           "text": "Reading", "accent": "#56d6a5", "answers": [("a", "Go on"), ("b", "Stop")],
           "parent": main}
ANSWERS = {"IsisPopup": [("Go on", 1, True), ("Stop", 0, False)]}


def greys_built():
    """A black and white profile made from an invented measurement."""
    from tests.test_bw_mode_correction import chart
    from workflow.bw_mode import profile
    from workflow.bw_mode.correction import Reading
    folder = WORK / "greys"
    folder.mkdir(exist_ok=True)
    ti2, ti3 = chart(folder, repeats=3)
    return profile.make(Reading.of_files(ti3, ti2), folder, measurement=ti3,
                        settings={}, project="Greys")


def build(cls):
    kw = {}
    if cls.__name__ == "BuiltDialog":
        from ui.tabs.tab_profile import TabProfile
        BY_NAME.update(tab=TabProfile(runner, settings, main), made=greys_built())
        KEPT.append(BY_NAME["tab"])
    if cls.__name__ == "CxfConditionDialog":
        BY_NAME["conditions"] = SimpleNamespace(
            available=["M0", "M1"], preselect="M0", selected=None, selected_raw="")
    for k, p in list(inspect.signature(cls.__init__).parameters.items())[1:]:
        if k == "answers":
            kw[k] = ANSWERS.get(cls.__name__, BY_NAME[k])
        elif p.default is inspect.Parameter.empty or k in ("parent", "settings"):
            kw[k] = BY_NAME[k]
    return cls(**kw)


def classes() -> list:
    out = {}
    for m in pkgutil.walk_packages(ui.__path__, "ui."):
        mod = importlib.import_module(m.name)
        for n, c in vars(mod).items():
            if (inspect.isclass(c) and issubclass(c, QDialog)
                    and c.__module__ == mod.__name__):
                out[c.__name__] = c
    return sorted(out.items())


def asked(call, brief: bool = False) -> dict:
    """The place of the window *call* opens and waits for; empty if it opened none."""
    got = {}
    timer = QTimer()
    timer.setInterval(5)

    def look() -> None:
        dlg = app.activeModalWidget()
        if dlg is not None and dlg.isVisible():
            timer.stop()
            if not got:
                got.update(judge(dlg, brief))
            dlg.done(0)
            timer.start()       # a call may ask a second question
    timer.timeout.connect(look)
    timer.start()
    call()
    timer.stop()
    return got


def built_in_a_method() -> dict:
    """Windows the tabs build inside a method, opened through that method. A sample: a new one is
    caught by the source check in the test, not here."""
    from ui.tabs.tab_check_refine import TabCheckRefine
    from ui.tabs.tab_measure import TabMeasure
    from ui.tabs.tab_profile import TabProfile
    from workflow.profcheck_runner import ProfcheckResult
    from workflow.refine_plan import OUTLIER, RefinePlan, StripAdvice
    m, b, c = (cls(runner, settings, main) for cls in (TabMeasure, TabProfile, TabCheckRefine))
    KEPT.extend((m, b, c))
    m.show()
    m._verification_preflight_due = lambda: True
    m._preflight_chart_row = lambda: SimpleNamespace(chart=None, assessment=None)
    m._preflight_selection = lambda: (None, None, None)
    m._another_window_is_open = lambda _why: False
    m._verification_preflight_html = lambda row, short=False: (
        "Before you measure", "A sentence of the pre-flight that makes it tall.<br>" * 25)
    # On macOS this box is 144 px taller once it is shown than Qt thought when it chose the
    # place (683 and 827 px); here it is not. So it is put where macOS leaves it.
    import ui.tabs.tab_measure as TM
    fits = TM._preflight_fits

    def grown(box) -> bool:
        if box.isVisible():
            box.move(box.x(), box.y() + 72)
        return fits(box)
    TM._preflight_fits = grown
    icc = WORK / "My-Paper.icc"
    strips = [StripAdvice(f"A{x}", OUTLIER, f"A{x}27", 6.5, 9) for x in "ABCDEFGHIJKLMNOP"]
    plan = RefinePlan(1.0, 1944, 615, 3.0, False, "dE00", first=strips, rest=[])
    c._ti3_path = WORK / "My-Paper.ti3"
    return {
        "Measure: verification saved": lambda: m._show_verification_saved(
            WORK / "My-Paper-verify.ti3"),
        "Measure: every strip read": m._show_all_stripes_done,
        "Measure: several reads": lambda: m._show_completion_dialog(
            WORK / "My-Paper.ti3", [WORK / "read1.ti3", WORK / "read2.ti3"]),
        "Measure: before a verification": m._show_verification_preflight_now,
        "Measure: wrong position": m._on_sensor_wrong_position,
        "Measure: page filed": lambda: m._say_page_filed("A page", "It is filed. " * 40),
        "Measure: averaging failed": lambda: m._show_average_failed_dialog("detail"),
        "Build: calibration applied": lambda: b._show_applycal_result_dialog(icc),
        "Build: profile built": lambda: b._show_build_result_dialog(icc, []),
        "Check: result": lambda: c._show_result_dialog(
            ProfcheckResult(avg_de=0.91, peak_de=6.53, raw_log=""), plan, None),
    }


def questions() -> dict:
    from ui.dialogs.name_prompt import ask_for_project_name
    from ui.dialogs.project_picker import choose_project
    from ui.warning_sign import inform, warn
    long = "A sentence that is fairly long, to make this box grow. " * 12
    inner = QPlainTextEdit(main)
    named = {k: (lambda *a: None) if "check" in k else WORK if "dir" in k else "My-Paper"
             for k, p in list(inspect.signature(ask_for_project_name).parameters.items())[1:]
             if p.default is inspect.Parameter.empty}
    return {
        "box: short": lambda: inform(main, "Title", "Short text."),
        "box: long": lambda: warn(inner, "Title", long),
        "box: no parent": lambda: warn(None, "Title", "Short text."),
        "box: many lines": lambda: warn(main, "Title", "\n".join(["A line"] * 60)),
        "the project's name": lambda: ask_for_project_name(main, **named),
        "the project list": lambda: choose_project(main, WORK),
    }


KEPT: list = []      # the tabs, alive to the end
#: main window partly off the first screen, its middle still on it
EDGES = {"bottom right": (1108, 697), "top left": (-400, -250)}
out: dict = {"first": {}, "second": {}, "failed": {}, "screens": len(app.screens()),
             **{where: {} for where in EDGES}}
for k in range(3):
    (WORK / f"Project-{k}").mkdir()
    (WORK / f"Project-{k}" / "project.json").write_text(
        '{"schema_version": 2, "current_run": "", "runs": []}', encoding="utf-8")
# The second screen: the windows that take a size of their own. A window that leaves its size to
# Qt comes up at its LEAST size when the offscreen plugin opens it on the second screen: so does a
# plain QDialog with a label, without any of our code. Not checked on a real second monitor.
second = app.screens()[1].availableGeometry()
for where, at in (("first", (640, 190)), ("second", (second.x() + 90, second.y() + 250)),
                  *EDGES.items()):
    brief = where in EDGES
    place_main(*at)
    for name, cls in classes():
        if name in NOT_OPENED or (where == "second" and name not in (
                "MergeMeasurementsDialog", "MeasurementReportDialog", "SoftproofDialog",
                "SettingsDialog")):
            continue
        try:
            dlg = build(cls)
            dlg.show()
            out[where][name] = judge(dlg, brief)
            if brief and hasattr(dlg, "_on_fold_toggled"):
                dlg._push_live_preview = lambda *a: None      # a web view: not in this probe
                dlg._on_fold_toggled(not dlg._cube_shown)
                wait(20)
                grown = dlg.frameGeometry()
                out[where][name + ", preview folded or unfolded"] = {
                    "at": rect(grown), "soon": [0, 0], "want": [grown.x(), grown.y()],
                    "stays": True}
            dlg.hide()
            dlg.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        except Exception as exc:      # noqa: BLE001 - reported, and red in the test
            out["failed"][name] = f"{type(exc).__name__}: {exc}"
    for name, call in questions().items():
        out[where][name] = asked(call, brief)
where = "first"
place_main(640, 190)
for name, call in built_in_a_method().items():
    print("OPENING", name, flush=True)
    out[where][name] = asked(call)
    if not out[where][name]:
        out["failed"][name] = "opened no window"
        del out[where][name]
print("RESULT " + json.dumps(out), flush=True)
os._exit(0)
