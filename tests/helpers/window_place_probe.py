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
os.environ["CHROMIQ_SETTINGS_FILE"] = str(WORK / "settings.ini")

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


def judge(dlg) -> dict:
    """Where the window is, where the rule wants it, and whether a move by hand holds."""
    wait(SETTLE_MS + 60)
    frame = dlg.frameGeometry()
    area = main.screen().availableGeometry()
    want = spot(frame.size(), main.frameGeometry(), area)
    dlg.move(frame.topLeft() + QPoint(-37, 23))
    put = dlg.pos()
    wait(SETTLE_MS + 60)
    return {"at": rect(frame), "want": [want.x(), want.y()],
            "stays": dlg.pos() == put, "inside": area.contains(frame)}


BY_NAME = {"settings": settings, "runner": runner, "bin_dir": WORK, "values": {}, "rows": [],
           "groups": [], "shown": set(), "conditions": None, "name": "chart.cxf",
           "run_ids": ["run1", "run2"], "old_name": "Old", "new_name": "New",
           "old_root": WORK / "Old", "new_root": WORK / "New", "latest": "9.9.9",
           "title": "A title", "body": "A sentence that makes this window grow. " * 20,
           "text": "Reading", "accent": "#56d6a5", "answers": [("a", "Go on"), ("b", "Stop")],
           "parent": main}
ANSWERS = {"IsisPopup": [("Go on", 1, True), ("Stop", 0, False)]}


def build(cls):
    kw = {}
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


def asked(call) -> dict:
    """The place of the window *call* opens and waits for."""
    got = {}

    def look() -> None:
        dlg = app.activeModalWidget()
        if dlg is None:
            QTimer.singleShot(20, look)
            return
        got.update(judge(dlg))
        dlg.done(0)
    QTimer.singleShot(0, look)
    call()
    return got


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


out: dict = {"first": {}, "second": {}, "failed": {}, "screens": len(app.screens())}
for k in range(3):
    (WORK / f"Project-{k}").mkdir()
    (WORK / f"Project-{k}" / "project.json").write_text(
        '{"schema_version": 2, "current_run": "", "runs": []}', encoding="utf-8")
# The second screen: the windows that take a size of their own. A window that leaves its size to
# Qt comes up at its LEAST size when the offscreen plugin opens it on the second screen: so does a
# plain QDialog with a label, without any of our code. Not checked on a real second monitor.
second = app.screens()[1].availableGeometry()
for where, at in (("first", (640, 190)), ("second", (second.x() + 90, second.y() + 250))):
    place_main(*at)
    for name, cls in classes():
        if name in NOT_OPENED or (where == "second" and name not in (
                "MergeMeasurementsDialog", "MeasurementReportDialog", "SoftproofDialog",
                "SettingsDialog")):
            continue
        try:
            dlg = build(cls)
            dlg.show()
            out[where][name] = judge(dlg)
            dlg.hide()
            dlg.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        except Exception as exc:      # noqa: BLE001 - reported, and red in the test
            out["failed"][name] = f"{type(exc).__name__}: {exc}"
    for name, call in questions().items():
        out[where][name] = asked(call)
print("RESULT " + json.dumps(out), flush=True)
os._exit(0)
