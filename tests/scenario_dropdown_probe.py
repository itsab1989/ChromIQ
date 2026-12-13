"""One process per language: the usage-scenario dropdown at the 1079-px cap.

    python tests/scenario_dropdown_probe.py <language> <output-root>

Prints one JSON object. Imported by
`tests/test_the_usage_scenario_is_a_dropdown.py`, which runs it per language
(a process each, for the reason `tests/scanner_floor_probe.py` gives).

The window on a 1079-px screen is capped at 934 px (the comments at
`ScannerProfileDialog._on_printer_toggled`). The radios once overlapped the
rows under them there; this sits the window at 934 and, in every scenario,
lists every pair of visible controls in the left column that overlap, and how
tall the scenario block is (the top of its label to the top of the next
question, "Create profile using:").
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PyQt6.QtCore import QRect                                   # noqa: E402
from PyQt6.QtWidgets import QApplication                         # noqa: E402

from tests.scanner_floor_probe import (FakeSettings, _leaves,    # noqa: E402
                                       dress_the_app, require_language,
                                       settle)

CAPPED_H = 934          # the window's height on a 1079-px screen


def overlaps(dlg) -> list:
    content = dlg._scroll.widget()
    rects = [(w, QRect(w.mapTo(content, w.rect().topLeft()), w.size()))
             for w in _leaves(content) if w.width() > 0 and w.height() > 0]
    bad = []
    for i, (a, ra) in enumerate(rects):
        for b, rb in rects[i + 1:]:
            if a.isAncestorOf(b) or b.isAncestorOf(a):
                continue
            hit = ra.intersected(rb)
            if hit.width() > 1 and hit.height() > 1:
                def name(w):
                    t = w.text() if callable(getattr(w, "text", None)) else ""
                    return f"{type(w).__name__}({str(t)[:30]!r})"
                bad.append(f"{name(a)} {ra.getRect()} x {name(b)} "
                           f"{rb.getRect()}")
    return bad


def measure(app, lang, out_dir) -> dict:
    from core.i18n import set_language
    set_language(lang)
    require_language(lang)
    from ui.dialogs import scanner_colprof as sc
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    dlg = ScannerProfileDialog(object(), FakeSettings(out_dir))
    dlg.show()
    settle(app, dlg)
    dlg.resize(dlg.width(), CAPPED_H)
    settle(app, dlg, 10)
    content = dlg._scroll.widget()

    def top(w):
        return w.mapTo(content, w.rect().topLeft()).y()

    out = {"lang": lang, "window_h": dlg.height(), "scenarios": {}}
    for key in sc.SCENARIOS:
        dlg._select_scenario(key)
        settle(app, dlg, 10)
        out["scenarios"][key] = {
            "chosen": dlg._lit_scenario() == key,
            "printer_box_shown": dlg._printer_box.isVisible(),
            "printer_box_h": dlg._printer_box.height(),
            "printer_box_min_h": dlg._printer_box.minimumSizeHint().height(),
            "block_h": top(dlg._mode_chromiq) - top(dlg._scenario_label),
            "overlaps": overlaps(dlg),
        }
    dlg.close()
    return out


def main(argv):
    lang = argv[1] if len(argv) > 1 else "en"
    out_dir = argv[2] if len(argv) > 2 else "."
    app = QApplication.instance() or QApplication([])
    dress_the_app(app)
    print(json.dumps(measure(app, lang, out_dir)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
