"""4.3.136: the buttons of an open window through a switch of the appearance.

Dark writes every button in Menlo and the other two appearances in Inter
(`ui/styles.py`, since 2.0.5): that is the look of Dark, not a leftover. So a
switched window must have the buttons of a window opened afterwards, and
nothing but the family may change: not the size, the weight or the height
(one pixel is Menlo's own taller line, on the small buttons).

In a process of its own, because it needs the whole application sheet.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CHILD = r'''
import json, sys
from pathlib import Path
from PyQt6.QtCore import QEvent
from PyQt6.QtGui import QFontInfo
from PyQt6.QtWidgets import QApplication, QPushButton, QWidget
app = QApplication([])
app.setStyle("Fusion")
from core.numeric_locale import pin_c_numeric_locale
pin_c_numeric_locale()
from core.argyll_runner import ArgyllRunner
from core.settings import AppSettings
from ui import theme, widgets
keep = widgets.ButtonFontFilter(app)
app.installEventFilter(keep)
s = AppSettings()
runner = ArgyllRunner(s)
from ui.dialogs.measurement_report_dialog import MeasurementReportDialog
from ui.dialogs.profile_info_dialog import ProfileInfoDialog
from ui.dialogs.scanin_dialog import ScannerProfileDialog
from ui.dialogs.settings_dialog import SettingsDialog
from ui.dialogs.thresholds_dialog import ThresholdsDialog
from ui.dialogs.ti3_info_dialog import Ti3InfoDialog
from ui.dialogs.welcome_dialog import WelcomeDialog
from ui.tooltip_button import _InfoDialog
MAKE = {
    "preferences": lambda: SettingsDialog(s),
    "limits": lambda: ThresholdsDialog(s),
    "help": lambda: _InfoDialog("Title", "Plain words", None),
    "Help window": lambda: WelcomeDialog(s, None, initial_mode=theme.active_mode()),
    "measurement info": lambda: Ti3InfoDialog(None, s),
    "profile info": lambda: ProfileInfoDialog(None, s),
    "scanner": lambda: ScannerProfileDialog(runner, s),
    "report": lambda: MeasurementReportDialog(s),
}


def settle():
    for _ in range(4):
        app.processEvents()


def look(w):
    out = []
    for b in w.findChildren(QPushButton):
        b.ensurePolished()
        f = b.font()
        out.append([b.text(), QFontInfo(f).family(), f.pixelSize(),
                    f.pointSizeF(), f.weight(), b.height()])
    return out


def paint(mode, w=None):
    s.set("appearance", mode)
    theme.apply_appearance(app, None, mode)
    if w is not None:                   # what MainWindow.apply_theme does
        for x in [*w.findChildren(QWidget), w]:
            if callable(getattr(x, "set_appearance", None)):
                x.set_appearance(mode)
        widgets.restyle_for_mode(w, mode)
    settle()


found = {}
for name, make in MAKE.items():
    for old, new in (("light", "dark"), ("dark", "light")):
        paint(old)
        w = make()
        w.show()
        settle()
        before = look(w)
        paint(new, w)
        after = look(w)
        fresh = make()
        fresh.show()
        settle()
        found[f"{name}: {old} to {new}"] = [before, after, look(fresh)]
        for x in (w, fresh):
            x.done(0)
            x.deleteLater()
        settle()
        # (processEvents alone never deletes them, and every later switch
        # would restyle them again)
        app.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
Path(sys.argv[1]).write_text(json.dumps(found), encoding="utf-8")
import os
os._exit(0)
'''


def test_only_the_family_of_a_button_changes_and_only_as_in_a_fresh_window(tmp_path):
    out = tmp_path / "found.json"
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen",
               CHROMIQ_SETTINGS_FILE=str(tmp_path / "s.ini"),
               PYTHONPATH=str(ROOT))
    p = subprocess.run([sys.executable, "-c", CHILD, str(out)], cwd=ROOT,
                       env=env, capture_output=True, text=True,
                       encoding="utf-8", timeout=600)
    assert out.exists(), p.stderr[-3000:]
    found = json.loads(out.read_text(encoding="utf-8"))
    assert len(found) == 16
    for name, (before, after, fresh) in found.items():
        assert before, name
        assert after == fresh, (name, [q for q in zip(after, fresh) if q[0] != q[1]][:3])
        wrong = [(a, b) for a, b in zip(before, after)
                 if [a[0], *a[2:5]] != [b[0], *b[2:5]] or abs(a[5] - b[5]) > 1]
        assert len(before) == len(after) and not wrong, (name, wrong[:3])
