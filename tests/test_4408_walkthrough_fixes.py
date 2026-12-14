# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""The 4.3.108 walkthrough's findings, fixed before the release.

1. The switch's (i) says the three switches were there UNTIL 4.3.107, in
   every language.
3. Step 2 of a printer profile measured with a camera: the light check said
   again after [DONE] has its verdicts under its heading (the fall-off line
   came first and the check's own lines were never kept), and a heading with
   nothing under it is never printed.
4. The opening "Nothing is loaded yet ... everyday settings" line is taken
   back when a camera scenario is picked while it is all the log says.
6. Preferences: unticking "Camera profiles (beta)" keeps the lens database
   and the Raw photos group until the restart, as every other part does.
8. The colprof preview's placeholders: "<measurements>" translated, the file
   name word "scanner" never."""
from __future__ import annotations

import inspect
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.test_4405_review_fixes import _dialog            # noqa: E402
from workflow.camera_frame import support as cf              # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LANGS = sorted(p.stem for p in (ROOT / "data/i18n").glob("*.json"))


@pytest.fixture
def frame_beta():
    cf.set_enabled_for_this_process(True)
    yield
    cf.set_enabled_for_this_process(None)


# ------------------------------------------------------------------ 1
def test_the_three_switches_were_there_until_4_3_107():
    from ui.dialogs import camera_beta_help
    src = inspect.getsource(camera_beta_help)
    assert "Until ChromIQ 4.3.107 these were three switches" in src
    assert "Until ChromIQ 4.3.108" not in src
    for code in LANGS:
        cat = json.loads((ROOT / f"data/i18n/{code}.json")
                         .read_text(encoding="utf-8"))
        hits = {k: v for k, v in cat.items()
                if k.startswith("Until ChromIQ 4.3.10")
                and "three switches" in k}
        assert len(hits) == 1, code
        (key, value), = hits.items()
        assert "4.3.107" in key and "4.3.107" in value, code
        assert "4.3.108" not in value, code


# ------------------------------------------------------------------ 3
def _framed_page(d):
    frame, patches, ids, rgb = [], [], [], []
    for i in range(24):
        loc = f"A{i + 1}"
        colour = ("white", "black", "grey")[i % 3]
        frame.append({"loc": loc, "colour": colour, "page": 0})
        patches.append({"loc": loc, "page": 0, "x": float(i % 6) * 10,
                        "y": float(i // 6) * 10, "w": 5.0, "h": 5.0})
        v = {"white": 245, "black": 20, "grey": 123}[colour] / 2.55
        ids.append(loc)
        rgb.append((v, v, v))
    d._layout = {"edge_frame": {"mode": "measured", "patches": frame},
                 "patches": patches}
    d._job_is_linear = lambda job: True
    d._job_curve = lambda job: True
    return SimpleNamespace(ids=ids, scan_rgb=rgb)


def test_step_2_says_its_light_check_again_under_the_heading(
        qapp, tmp_path, frame_beta):
    d = _dialog(tmp_path)
    try:
        scan = _framed_page(d)
        d._light_verdicts = []
        d._light_uneven = {}
        d._fall_off_done_pages = {1}
        # step 2 says its fall-off line BEFORE the light check
        fall = "Light fall-off correction (page 1), test line."
        d._light_verdict_add(1, fall)
        d._log.clear()
        d._report_light_evenness({"kind": "camera_values", "page": 1}, None,
                                 scan)
        first = d._log.toPlainText().splitlines()
        d._log.clear()
        d._say_light_again()
        lines = d._log.toPlainText().splitlines()
        assert lines[0].startswith("Light check, page 1 (said again")
        # the check's own verdicts (the raw photo's note and the even line)
        # come first, the fall-off line last
        assert lines[-1] == fall
        assert len(lines) >= 3
        assert all(ln in first for ln in lines[1:-1])
        # a second shot of the page adds nothing twice
        d._report_light_evenness({"kind": "camera_values", "page": 1}, None,
                                 scan)
        d._log.clear()
        d._say_light_again()
        assert d._log.toPlainText().splitlines() == lines
    finally:
        d.deleteLater()


def test_a_heading_with_nothing_under_it_is_never_printed(
        qapp, tmp_path, frame_beta):
    d = _dialog(tmp_path)
    try:
        d._light_verdicts = [(1, ["uneven line"])]
        d._light_uneven = {1: {"uneven line"}}
        d._fall_off_done_pages = {1}
        d._log.clear()
        d._say_light_again()
        assert d._log.toPlainText() == ""
    finally:
        d.deleteLater()


# ------------------------------------------------------------------ 4
def test_a_camera_scenario_takes_the_opening_everyday_line_back(
        qapp, tmp_path, frame_beta):
    d = _dialog(tmp_path)
    try:
        d._log.clear()
        d._say_what_nothing_loaded_starts_from()
        assert d._log.toPlainText().startswith("Nothing is loaded yet")
        d._take_back_nothing_loaded_line()
        assert d._log.toPlainText() == ""
        # once something else was said, the log is left alone
        d._say_what_nothing_loaded_starts_from()
        d._log.appendPlainText("something else")
        d._take_back_nothing_loaded_line()
        assert "something else" in d._log.toPlainText()
        assert "Nothing is loaded yet" in d._log.toPlainText()
    finally:
        d.deleteLater()


def test_both_camera_entries_take_it_back():
    from ui.dialogs import scanin_camera_printer as cp
    src = inspect.getsource(cp.CameraPrinterMixin._camera_scenario_picked)
    assert "if key in (CAMERA_PRINTER, CAMERA_INSTRUMENT):" in src
    assert "self._take_back_nothing_loaded_line()" in src


# ------------------------------------------------------------------ 6
def test_unticked_the_parts_stay_until_the_restart(monkeypatch):
    from ui.dialogs.settings_dialog import SettingsDialog
    from workflow import camera_beta

    class _Check:
        def __init__(self, on):
            self.on = on

        def isChecked(self):
            return self.on

    for running, ticked, shown in ((True, False, True), (True, True, True),
                                   (False, True, True),
                                   (False, False, False)):
        monkeypatch.setattr(camera_beta, "enabled", lambda r=running: r)
        stub = SimpleNamespace(_camera_beta_check=_Check(ticked))
        assert SettingsDialog._camera_beta_parts_shown(stub) is shown
    src = inspect.getsource(SettingsDialog)
    assert "toggled.connect(self._lens_db_box.setVisible)" not in src
    assert "toggled.connect(self._show_raw_paths)" not in src
    # what is shown is also saved: the Raw photos paths typed after
    # unticking are not dropped on OK (the review of these fixes)
    assert "if self._camera_beta_parts_shown():" in src
    assert "if self._camera_beta_check.isChecked():\n            s.set(\"raw_libraw_path\"" not in src


# ------------------------------------------------------------------ 8
def test_the_colprof_preview_placeholders():
    from ui.dialogs import scanin_dialog
    src = inspect.getsource(scanin_dialog.ScannerProfileDialog
                            ._update_command_preview)
    assert 'tr("<measurements>")' in src
    for code in LANGS:
        cat = json.loads((ROOT / f"data/i18n/{code}.json")
                         .read_text(encoding="utf-8"))
        # "scanner" is part of the file name ChromIQ writes
        # (`_default_profile_name`), so it is never translated
        assert cat["<chart name> scanner"].endswith("> scanner"), code
        assert cat["<measurements>"].startswith("<"), code
        assert cat["<measurements>"] != "<measurements>", code
    de = json.loads((ROOT / "data/i18n/de.json").read_text(encoding="utf-8"))
    assert de["<chart name> scanner"] == "<Chart-Name> scanner"
    assert de["<measurements>"] == "<Messwerte>"
