#!/usr/bin/env python3
"""On screen: colprof's rare "CAM clip" stop, built once more without B2A.

4.3.105. Opens Tools > Build profile with scanner or camera in a real window,
sets the window's command for 100 patches or more (Profile type cLUT XYZ,
Quality High, white point -u -R), and builds from
``tests/data/colprof_camclip_frame.ti3``: a SIMULATED 525-patch camera read on
which colprof 3.5.0 arm64 stops with "Unexpected failure to return 1 solution
on CAM clip for input to output table". The photo it was read from was not
kept, so the build starts from the read (``_build_profile``, the method the
Build button ends in); everything from there on is the window's own code.

Photographs the window when it opens and when the build has ended, and copies
the window's log into the notes, so the M-SCAN-COLPROF-NO-B2A-RETRY lines and
the [OK] line can be read beside the picture.

    export CHROMIQ_SETTINGS_FILE=<report folder>/driver.ini
    python scripts/drive_colprof_camclip_retry.py <report folder>
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

assert os.environ.get("CHROMIQ_SETTINGS_FILE"), \
    "SANDBOX THE SETTINGS FIRST: export CHROMIQ_SETTINGS_FILE=<folder>/driver.ini"

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from userdrive import Drive  # noqa: E402

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else
           Path.home() / "Desktop" / "ChromIQ-work" / "camclip-onscreen")
DATA = ROOT / "tests" / "data" / "colprof_camclip_frame.ti3"


def script(d):
    from ui.dialogs import scanner_colprof
    from workflow import measurement_messages as M
    d.launch_tool("scanner_profile")
    yield 2500
    dlg = d.top_dialog("ScannerProfileDialog")
    assert dlg is not None, "the scanner window did not open"
    setup = scanner_colprof.SETUP_LARGE
    dlg._ptype.setCurrentIndex(dlg._ptype.findData(setup["ptype"]))
    dlg._pq.setCurrentIndex(dlg._pq.findData(setup["quality"]))
    dlg._adv_vals["wp_mode"] = setup["wp_mode"]
    yield 500
    d.shot(dlg, "01-window-open")
    work = d.out / "build"
    work.mkdir(parents=True, exist_ok=True)
    ti3 = work / "Camera-Target scanner.ti3"
    shutil.copy2(DATA, ti3)
    params = scanner_colprof.make_profile_params(
        ti3, "check", dlg._current_main_vals(), dlg._effective_adv())
    args = dlg._profiler._build_args(params)
    d.note("colprof arguments: " + " ".join(args))
    for flag in ("-ax", "-qh", "-u", "-R"):
        assert flag in args, f"{flag} missing from {args}"
    d.later(lambda: dlg._build_profile([ti3], ti3.with_suffix("")))
    for _ in range(400):                 # up to 400 s
        yield 1000
        text = dlg._log.toPlainText()
        if "[OK]" in text or "[ERROR]" in text:
            break
    yield 1000
    d.shot(dlg, "02-build-ended")
    text = dlg._log.toPlainText()
    title, body = M.M_SCAN_COLPROF_NO_B2A_RETRY.render()
    d.note("retry announced: " + str(title in text and body in text))
    d.note("profile built: " + str("[OK]" in text))
    d.note("builder state: " + repr(dlg._profiler.no_b2a_retry))
    d.note("---- the window's log ----")
    for line in text.splitlines():
        d.note(line)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    sys.exit(Drive(OUT, time_limit_s=600).run(script))
