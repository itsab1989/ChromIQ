"""Review S10: with the sub-option "Measure with the i1iSis from ChromIQ"
off, START on an i1iSis chart loads NOTHING that can talk to a device: not
the job, not the transport, not the drive's window, not pyusb. Measured in a
fresh process (the suite's own process has imported them long ago), with
the real main window and the real START:

* the i1iSis Beta on, the sub-option off (the default);
* the i1iSis Beta OFF, the sub-option left ticked from an earlier session:
  then nothing of the drive package is read at all.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

PROBE = r"""
import json, os, sys
sys.path.insert(0, os.environ["CHROMIQ_ROOT"])
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox
app = QApplication([])
from ui.styles import WinButtonLayoutStyle
app.setStyle(WinButtonLayoutStyle("Fusion"))
from core.numeric_locale import pin_c_numeric_locale
pin_c_numeric_locale()
shown = []
QDialog.exec = lambda self: shown.append(self.windowTitle()) or 0
QMessageBox.exec = lambda self: shown.append(self.windowTitle()) or 0
from pathlib import Path
from workflow.isis import support
support.set_enabled_for_this_process(os.environ["PROBE_BETA"] == "1")
from tests._cal_target_fixture import make_window, show_run
win = make_window(app, Path(os.environ["CHROMIQ_PROBE_OUT"]))
win._settings.set("isis_drive_beta", True if os.environ["PROBE_TICK"] == "1"
                  else False)
show_run(win, app, win._file_mgr.project().current_run().id)
from tests.isis_drive.charts import side_for, write_ti2
run = win._file_mgr.project().current_run()
d = run.ensure_dir()
side = side_for()
ti2 = write_ti2(d / f"{run.stem}.ti2", side)
text = ti2.read_text(encoding="utf-8").replace(
    'COLOR_REP "RGB"', 'COLOR_REP "RGB"\nKEYWORD "TARGET_INSTRUMENT"\n'
    'TARGET_INSTRUMENT "X-Rite i1iSis"')
ti2.write_text(text, encoding="utf-8")
ti2.with_suffix(".ti1").write_text(text.replace("CTI2", "CTI1", 1),
                                   encoding="utf-8")
(d / f"{run.stem}.isis.json").write_text(json.dumps(side), encoding="utf-8")
tm = win._tab_measure
tm._ti1_path = ti2.with_suffix(".ti1")
before = sorted(m for m in sys.modules if m.startswith("workflow.isis.drive")
                or m in ("ui.isis_drive_window", "usb") or m.startswith("usb."))
if os.environ["PROBE_BETA"] == "1" and os.environ["PROBE_TICK"] == "1":
    # the probe's own check: no USB at all, so nothing is ever enumerated
    import core.usb_library as U
    U.table_backend = lambda system=None, dll_path=None: type(
        "NoUsb", (), {"backend": None, "problem": "probe", "kind": ""})()
tm._on_start()
app.processEvents()
loaded = sorted(m for m in sys.modules if m.startswith("workflow.isis.drive")
                or m in ("ui.isis_drive_window", "usb") or m.startswith("usb."))
print("PROBE" + json.dumps({"before": before, "loaded": loaded,
                            "shown": shown,
                            "drive": getattr(tm, "_isis_drive", None) is not None}),
      flush=True)
win.close()
os._exit(0)
"""


def _probe(tmp_path, beta: bool, tick: bool) -> dict:
    tmp_path.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.update(CHROMIQ_ROOT=str(ROOT), QT_QPA_PLATFORM="offscreen",
               CHROMIQ_SETTINGS_FILE=str(tmp_path / "settings.ini"),
               CHROMIQ_PROBE_OUT=str(tmp_path / "out"),
               PROBE_BETA="1" if beta else "0", PROBE_TICK="1" if tick else "0")
    try:
        r = subprocess.run([sys.executable, "-c", PROBE], capture_output=True,
                           text=True, encoding="utf-8", errors="replace",
                           env=env, cwd=str(tmp_path), timeout=600)
    except subprocess.TimeoutExpired:
        pytest.fail("the probe did not finish in 600 s (a loaded machine, or "
                    "a window waiting for an answer)")
    line = next((ln for ln in r.stdout.splitlines() if ln.startswith("PROBE")),
                None)
    assert line, f"probe failed (exit {r.returncode}):\n{r.stderr[-3000:]}"
    return json.loads(line[len("PROBE"):])


DEVICE_MODULES = ("workflow.isis.drive.job", "workflow.isis.drive.transport",
                  "workflow.isis.drive.family", "workflow.isis.drive.lines",
                  "ui.isis_drive_window", "usb")


def test_beta_on_sub_option_off_loads_nothing_that_talks_to_a_device(tmp_path):
    got = _probe(tmp_path, beta=True, tick=False)
    assert not got["drive"]
    assert not set(got["loaded"]) & set(DEVICE_MODULES), got["loaded"]
    # only the switch itself is read (`workflow.isis.drive.support`)
    assert set(got["loaded"]) <= {"workflow.isis.drive",
                                  "workflow.isis.drive.support"}, got
    assert got["shown"], "START showed the i1Profiler steps"


def test_beta_off_with_the_sub_option_ticked_loads_none_of_the_drive(tmp_path):
    got = _probe(tmp_path, beta=False, tick=True)
    assert not got["drive"]
    assert got["loaded"] == [], got["loaded"]


def test_the_probe_sees_a_loaded_drive(tmp_path):
    """The probe itself is not blind: with both on, START loads the drive
    (the probe gives it no USB library, so nothing is enumerated or sent)."""
    got = _probe(tmp_path, beta=True, tick=True)
    assert "ui.isis_drive_window" in got["loaded"], got
