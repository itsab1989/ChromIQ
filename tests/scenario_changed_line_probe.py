"""One process per language: the "changed settings" line at the 1079-px cap.

    python tests/scenario_changed_line_probe.py <language> <output-root>

Prints one JSON object; run per language by
`tests/test_a_changed_scenario_says_so_and_gives_it_back.py` (a process each,
for the reason `tests/scanner_floor_probe.py` gives). The window sits at
934 px, the measuring scenario is chosen and its quality changed by hand, and
the line under the list is measured: its height in lines, whether the link is
whole on one line, and every pair of overlapping controls in the left column.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PyQt6.QtWidgets import QApplication                         # noqa: E402

from tests.scanner_floor_probe import (FakeSettings, dress_the_app,  # noqa: E402
                                       require_language, settle)
from tests.scenario_dropdown_probe import CAPPED_H, overlaps     # noqa: E402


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
    dlg._select_scenario(sc.SCENARIO_INSTRUMENT)
    settle(app, dlg, 10)
    content = dlg._scroll.widget()
    before_h = content.sizeHint().height()
    note = dlg._scenario_note
    shown_before = note.isVisible()
    dlg._pq.setCurrentIndex(dlg._pq.findData("m"))
    settle(app, dlg, 10)
    line_h = note.fontMetrics().lineSpacing()
    margins = note.contentsMargins()
    text_h = note.height() - margins.top() - margins.bottom()
    out = {"lang": lang, "window_h": dlg.height(),
           "shown_before": shown_before, "shown": note.isVisible(),
           "lines": round(text_h / line_h, 2), "line_h": line_h,
           "grew_by": content.sizeHint().height() - before_h,
           "overlaps": overlaps(dlg)}
    dlg._on_scenario_note_link("scenario-again")
    settle(app, dlg, 10)
    out["shown_after_link"] = note.isVisible()
    out["overlaps_after_link"] = overlaps(dlg)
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
