"""One process per language: the scanner/camera window's bottom button grid.

    python tests/scanner_button_probe.py <language> <output-root>

Prints one JSON object on stdout. Run by
`tests/test_scanner_buttons_never_overlap.py`. A process per language for the
reason `tests/scanner_floor_probe.py` gives: the build button's label is
captured in strings that keep the language they were imported in.
"""
from __future__ import annotations

import json
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))

from PyQt6.QtGui import QFont, QFontMetrics                    # noqa: E402
from PyQt6.QtWidgets import QApplication                       # noqa: E402

from tests.scanner_floor_probe import (FakeSettings, dress_the_app,  # noqa: E402
                                       require_language, settle)

#: The six buttons of the grid, every one shown: Reveal and Install appear
#: after a build, and they are the row that pushed the build button under
#: "Close" in French (4.3.103).
BUTTONS = ("_save_defaults_btn", "_restore_defaults_btn", "_run_btn",
           "_close_btn", "_reveal_btn", "_install_btn")


def _text_px(btn) -> int:
    f = btn.font()
    fm = QFontMetrics(f)
    up = f.capitalization() == QFont.Capitalization.AllUppercase
    return max(fm.horizontalAdvance(ln.upper() if up else ln)
               for ln in (btn.text() or " ").split("\n"))


def look(dlg, where: str, names=BUTTONS) -> "list[str]":
    """Every overlap, every gap narrower than the grid's spacing, every
    button narrower than its own minimum or its label."""
    bad = []
    gap = max(dlg._btn_grid.horizontalSpacing(), 0)
    rects = {}
    for name in names:
        b = getattr(dlg, name)
        if not b.isVisible():
            bad.append(f"{where}: {name} is not shown")
            continue
        r = b.geometry()
        rects[name] = r
        if r.width() < b.minimumSizeHint().width():
            bad.append(f"{where}: {name} is {r.width()} px, below its minimum "
                       f"{b.minimumSizeHint().width()} ({b.text()!r})")
        if _text_px(b) > r.width() - 8:
            bad.append(f"{where}: {name}'s label needs {_text_px(b)} px in a "
                       f"{r.width()} px button ({b.text()!r})")
        lines = (b.text() or " ").count("\n") + 1
        if lines > 1:
            # A wrapped label needs every line AND the room above a capital's
            # accent: "CRÉER" lost its accent at 42 px (two 16 px lines and
            # 10 px), showed it at 46 (14 px). 18 px keeps 4 to spare.
            need = lines * QFontMetrics(b.font()).lineSpacing() + 18
            if r.height() < need:
                bad.append(f"{where}: {name} is {r.height()} px tall for "
                           f"{lines} lines, which need {need} ({b.text()!r})")
        if r.right() >= dlg._btn_row_w.width():
            bad.append(f"{where}: {name} ends at {r.right()}, past the grid's "
                       f"{dlg._btn_row_w.width()} px")
    if ("_run_btn" in rects and "_close_btn" in rects
            and rects["_run_btn"].height() != rects["_close_btn"].height()):
        bad.append(f"{where}: the build button and Close are not one height "
                   f"({rects['_run_btn'].height()} and "
                   f"{rects['_close_btn'].height()})")
    names = list(rects)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            ra, rb = rects[a], rects[b]
            if ra.intersects(rb):
                bad.append(f"{where}: {a} {ra.getRect()} overlaps {b} {rb.getRect()}")
            elif (ra.top() <= rb.bottom() and rb.top() <= ra.bottom()):
                between = max(rb.left() - ra.right() - 1, ra.left() - rb.right() - 1)
                if between < gap:
                    bad.append(f"{where}: {a} and {b} are {between} px apart, "
                               f"less than the grid's {gap}")
    return bad


def look_rows(dlg, where: str) -> "list[str]":
    """The frame Beta's combobox rows (light fall-off, lens distortion) and
    the line naming the lens (4.3.105): the label shows its whole text, the
    control has room and stands clear of the label and of its (i), and the
    row ends inside the settings pane."""
    from PyQt6.QtWidgets import QLabel
    bad = []
    pane = dlg._left_pane_w
    rows = (("light fall-off", dlg._fall_off_labels[0], dlg._fall_off),
            ("lens distortion", dlg._lens_labels[0], dlg._lens),
            ("lens line", dlg._lens_labels[1], dlg._lens_info))
    for name, lab, ctl in rows:
        if not ctl.isVisible():
            bad.append(f"{where}: the {name} row is not shown")
            continue
        fm = QFontMetrics(lab.font())
        if lab.text() and lab.width() < fm.horizontalAdvance(lab.text()):
            bad.append(f"{where}: the {name} label is cut "
                       f"({lab.width()} < {fm.horizontalAdvance(lab.text())})")
        lr = lab.mapTo(pane, lab.rect().topRight()).x()
        cl = ctl.mapTo(pane, ctl.rect().topLeft()).x()
        cr = ctl.mapTo(pane, ctl.rect().topRight()).x()
        if cl <= lr:
            bad.append(f"{where}: the {name} control overlaps its label")
        if ctl.width() < 120:
            bad.append(f"{where}: the {name} control is {ctl.width()} px wide")
        if cr > pane.width():
            bad.append(f"{where}: the {name} row runs out of the pane "
                       f"({cr} > {pane.width()})")
        if isinstance(ctl, QLabel) and ctl.wordWrap() \
                and ctl.heightForWidth(ctl.width()) > ctl.height() + 1:
            bad.append(f"{where}: the {name} is cut at the bottom")
        lay = ctl.parentWidget().layout()
        tips = [lay.itemAt(i).widget() for i in range(lay.count())
                if lay.itemAt(i).widget() not in (None, lab, ctl)]
        for t in tips:
            tl = t.mapTo(pane, t.rect().topLeft()).x()
            tr_ = t.mapTo(pane, t.rect().topRight()).x()
            if tl < cr:
                bad.append(f"{where}: the {name} control runs under its (i)")
            if tr_ > pane.width():
                bad.append(f"{where}: the {name} (i) is outside the pane")
    return bad


def look_preview_row(dlg, where: str) -> "list[str]":
    """The tool row under the preview (Rotate 90, Reset view, Pop out, Reset
    grid, Auto align, Check alignment) is wholly in view, and the preview's
    pane does not have to scroll to show it (4.3.105 walkthrough: at the
    window's minimum height the row was cut off at the bottom, French and
    English, because the preview kept a 460 px floor)."""
    bad = []
    vp = dlg._scroll_right.viewport()
    row = dlg._preview_btn_row
    if not row.isVisible():
        return [f"{where}: the preview's tool row is not shown"]
    top = row.mapTo(vp, row.rect().topLeft()).y()
    bottom = row.mapTo(vp, row.rect().bottomLeft()).y()
    if top < 0 or bottom >= vp.height():
        bad.append(f"{where}: the preview's tool row spans {top}..{bottom}, "
                   f"outside the {vp.height()} px the pane shows")
    if dlg._scroll_right.verticalScrollBar().maximum() > 0:
        bad.append(f"{where}: the preview's pane scrolls "
                   f"({dlg._scroll_right.verticalScrollBar().maximum()} px)")
    return bad


def measure(app, lang, out_dir, betas=False):
    from core.i18n import set_language
    set_language(lang)
    require_language(lang)
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    names = BUTTONS
    if betas:
        # the DCP Beta's "Install DCP (Lightroom / Camera Raw)" (4.3.105),
        # with the frame Beta's fall-off row in the window as well
        from workflow.camera_frame.support import set_enabled_for_this_process
        set_enabled_for_this_process(True)
        dlg = ScannerProfileDialog(object(), FakeSettings(
            out_dir, camera_profiles_beta=True))
        names = BUTTONS + ("_install_dcp_btn",)
    else:
        from workflow.camera_frame.support import set_enabled_for_this_process
        set_enabled_for_this_process(False)
        dlg = ScannerProfileDialog(object(), FakeSettings(out_dir))
    dlg.show()
    settle(app, dlg)
    opened = (dlg.width(), dlg.height())
    dlg._reveal_btn.setVisible(True)
    dlg._install_btn.setVisible(True)
    # …with the longer of the words each of them can switch to.
    from core.i18n import tr
    dlg._install_btn.setText(tr("Install ICC Profile Anyway") if betas
                             else tr("Install Profile Anyway"))
    dlg._reveal_btn.setText(tr("Reveal folder"))
    if betas:
        dlg._show_install_dcp(True)
        # the line under the distortion row, with a long lens name
        from workflow.lens_window import lens_line
        dlg._lens_info.setText(lens_line(
            "Sigma 18-35mm f/1.8 DC HSM Art", 35))
        dlg._lens_info_row.setVisible(True)
    bad = []
    labels = {}
    for mode, printer in (("scanner", False), ("printer", True)):
        dlg._mode_chromiq.setChecked(True)
        # with the camera Beta on, the camera rows are in the camera's
        # everyday entry only (4.3.112); the scanner's shows none of them
        dlg._select_scenario("printer" if printer else (
            "camera_everyday" if betas else "everyday"))
        dlg._apply_mode_title()
        for size_name, size in (("as it opens", opened),
                                ("at its minimum size",
                                 (dlg.minimumWidth(), dlg.minimumHeight()))):
            dlg.resize(*size)
            settle(app, dlg, 8)
            bad += look(dlg, f"{mode}, {size_name} {dlg.width()}x{dlg.height()}",
                        names)
            bad += look_preview_row(
                dlg, f"{mode}, {size_name} {dlg.width()}x{dlg.height()}")
            if betas and not printer:
                # set again here: a mode change re-syncs the line (and would
                # hide an empty one, which the check then reports)
                from workflow.lens_window import lens_line
                dlg._lens_info.setText(lens_line(
                    "Sigma 18-35mm f/1.8 DC HSM Art", 35))
                dlg._lens_info_row.setVisible(True)
                settle(app, dlg, 4)
                if not dlg._lens_info.text():
                    bad.append("the lens line was emptied before the check")
                bad += look_rows(dlg, f"{mode}, {size_name} "
                                 f"{dlg.width()}x{dlg.height()}")
        labels[mode] = dlg._run_btn.text()
    from core.i18n import current_language
    return {"lang": lang, "language_applied": current_language(),
            "bad": bad, "labels": labels,
            "pane": dlg._left_pane_w.width()}


def main(argv):
    lang = argv[1] if len(argv) > 1 else "en"
    out_dir = argv[2] if len(argv) > 2 else "."
    betas = len(argv) > 3 and argv[3] == "betas"
    app = QApplication.instance() or QApplication([])
    dress_the_app(app)
    print(json.dumps(measure(app, lang, out_dir, betas), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
