# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""4.3.107: every browse button of the scanner / camera window carries the
Measure accent's folder (Basti, 2026-12-13, on screen: the DCP Beta's second
and third light and the White sheet photo row had the neutral black folder
while every other browse button of the window is the Measure one). The
other Measure-tab windows that use `make_browse_button` (the target window,
the scanner profile options) already pass the Measure folder."""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MEASURE_WINDOWS = ("ui/dialogs/scanin_dialog.py",
                   "ui/dialogs/scanner_colprof.py")


def _browse_calls(rel):
    tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(
                node.func, "id", getattr(node.func, "attr", None)) \
                == "make_browse_button":
            yield node


def test_every_browse_button_of_the_measure_windows_is_the_measure_folder():
    seen = 0
    for rel in MEASURE_WINDOWS:
        for call in _browse_calls(rel):
            seen += 1
            kw = {k.arg: k.value for k in call.keywords}
            assert "color" not in kw, (rel, call.lineno)
            icon = kw.get("icon")
            assert isinstance(icon, ast.Constant) \
                and icon.value == "folder_measure", (rel, call.lineno)
    assert seen >= 10


def test_the_target_window_defaults_to_the_measure_folder():
    src = (ROOT / "ui/dialogs/scanin_target_dialog.py").read_text("utf-8")
    assert 'icon: str = "folder_measure"' in src
    assert 'icon="folder"' not in src


def test_the_three_buttons_show_the_measure_folder(qapp, tmp_path):
    from tests.test_4405_review_fixes import _dialog
    from workflow.camera_frame import support as cf
    cf.set_enabled_for_this_process(True)
    try:
        d = _dialog(tmp_path, camera_profiles_beta=True)
        try:
            for name in ("_dcp_second_btn", "_dcp_third_btn",
                         "_fall_off_sheet_btn", "_scan_browse"):
                btn = getattr(d, name, None)
                assert btn is not None, name
                assert btn.property("themed_folder_icon") == \
                    "folder_measure", name
        finally:
            d.deleteLater()
    finally:
        cf.set_enabled_for_this_process(None)
