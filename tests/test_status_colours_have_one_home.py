"""A status line takes its colour from `ui.status_colours`, never from a hex of
its own (the owner, 2026-12-29).

Every window had brought its own green, orange and red for "fine", "note this"
and "not found". Now there is one place. This file finds a new red, green,
yellow or orange written into `ui/`, and pins what the one place answers.
"""
from __future__ import annotations

import colorsys
import re
from pathlib import Path

import pytest
from PyQt6.QtWidgets import QLabel, QWidget

from ui.styles import SPEC_AMBER, SPEC_GREEN, SPEC_MAGENTA, TEXT_MAIN

UI = Path(__file__).resolve().parents[1] / "ui"

_REPORT = "the measurement report keeps its own look for now"
_BLOCKS = "an error that blocks the step"
_CHART = "a mark drawn on the chart itself"
_SHEET = "an application-wide sheet's own error, danger, log or tab colour"
#: file -> {hex: reason}; "*" allows the whole file.
ALLOWED = {
    "dialogs/measurement_report_dialog.py": {"*": _REPORT},
    "dialogs/thresholds_dialog.py": {"*": _REPORT},
    "dialogs/drift_plot_dialog.py": {"*": "the colours of the plot's own dots"},
    "cr30_pictograms.py": {"*": "drawings, in the Measure tab's green"},
    "tiff_preview.py": {h: _CHART for h in (
        "#2fa36b", "#e08a00", "#ffbc55", "#ff2b2b", "#ffd400", "#1fd65f",
        "#1f8f6b", "#e0564b")},
    "i1io_table_window.py": {h: "the table's stop and arm buttons" for h in (
        "#c62828", "#8e1b1b", "#b71c1c")},
    "styles.py": {h: _SHEET for h in (
        "#7a2424", "#ff9090", "#5a1e1e", "#e34d4d")},
    "light_styles.py": {h: _SHEET for h in (
        "#0f7a5a", "#ef9a9a", "#c62828", "#8a6500", "#2a6e2a")},
    "tabs/tab_measure.py": {h: "the IMPORT box, in the tab's own green" for h in (
        "#157a52", "#23553f", "#2f6b52")},
    "dialogs/scanin_dialog.py": {
        "#0a7a58": "the command box, in the window's own green",
        "#d9534f": "a box that flashes when it must be ticked first"},
    "dialogs/settings_dialog.py": {
        "#d39b1e": "the frame of a value that is allowed but low",
        "#e05252": _BLOCKS},
    "dialogs/layout_options_panel.py": {"#d9534f": _BLOCKS},
    "dialogs/name_prompt.py": {"#e05555": _BLOCKS},
    "i1io_only_strips.py": {"#e05555": _BLOCKS},
    "tabs/tab_chart.py": {"#e05252": _BLOCKS},
    "ti2_loader.py": {"#e05555": _BLOCKS},
    "txt_loader.py": {"#e05555": _BLOCKS},
}
_ACCENTS = {SPEC_GREEN, SPEC_AMBER, SPEC_MAGENTA}


def _is_a_status_hue(value: str) -> bool:
    r, g, b = (int(value[i:i + 2], 16) / 255 for i in (1, 3, 5))
    hue, sat, val = colorsys.rgb_to_hsv(r, g, b)
    hue *= 360
    if value in _ACCENTS or sat < .35 or val < .3:
        return False
    return hue <= 62 or hue > 346 or 85 <= hue <= 165


def _hues(text: str) -> "list[tuple[int, str]]":
    """The status hues in the code of ``text`` (its ``#`` comments left out)."""
    found = []
    for n, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("#"):
            continue
        # quoted, or inside a style: not an issue number or a word in prose
        for m in re.finditer(r"#([0-9a-fA-F]{6})(?=[\"';)\s])", line):
            before = line[:m.start()].rstrip()
            if before.endswith(('"', "'", ":", "solid", "{")):
                value = m.group(0).lower()
                if _is_a_status_hue(value):
                    found.append((n, value))
    return found


def test_no_window_writes_a_status_colour_of_its_own():
    new = []
    for path in sorted(UI.rglob("*.py")):
        name = path.relative_to(UI).as_posix()
        allowed = ALLOWED.get(name, {})
        if "*" in allowed:
            continue
        new += [f"ui/{name}:{n}  {value}" for n, value in
                _hues(path.read_text(encoding="utf-8"))
                if value not in allowed]
    assert not new, (
        "A green, amber or red written into a window. For a status line use "
        "`ui.status_colours.set_status_ink(label, 'ok' | 'hint' | 'problem')`; "
        "if it is something else, add it to ALLOWED with the reason:\n"
        + "\n".join(new))


def test_every_allowance_is_still_needed():
    stale = []
    for name, allowed in ALLOWED.items():
        text = (UI / name).read_text(encoding="utf-8").lower()
        stale += [f"{name} {h}" for h in allowed if h != "*" and h not in text]
    assert not stale, stale


@pytest.mark.parametrize("line", (
    'set_ink(lbl, "#e6a23c", " font-size: 11px;")',
    'lab.setStyleSheet("font-size: 11px; color: #4CAF50; padding: 2px;")',
    "html = f\"<span style='color:#c47f17'>\"",
    '"QLabel { border: 1px solid #ff5252; }"'))
def test_the_finder_sees_a_new_one(line):
    assert _hues(line)


def test_the_finder_leaves_greys_accents_and_comments_alone():
    assert not _hues(f'a = "#909090"; b = "{SPEC_GREEN}"\n# was "#e6a23c"')


# ---- what the one place answers -------------------------------------------

@pytest.mark.parametrize("kind, light, dark", (
    ("ok", "#449e7b", SPEC_GREEN),
    ("hint", "#af7e26", SPEC_AMBER),
    ("problem", "#dd3f66", SPEC_MAGENTA)))
def test_the_three_kinds(kind, light, dark):
    from ui.neutral_styles import NM_TEXT_MAIN
    from ui.status_colours import status_ink
    assert status_ink(kind, "light") == light
    assert status_ink(kind, "dark") == dark
    assert status_ink(kind, "neutral") == NM_TEXT_MAIN


def test_a_label_follows_the_appearance(qapp, monkeypatch):
    """Preferences, opened in Light, previewed in Dark and Neutral."""
    from ui import theme
    from ui.neutral_styles import NM_TEXT_MAIN
    from ui.status_colours import set_status_ink
    from ui.widgets import reapply_ink, set_ink
    monkeypatch.setattr(theme, "active_mode", lambda: "light")
    root = QWidget()
    hint, plain = QLabel("a", root), QLabel("b", root)
    set_status_ink(hint, "hint", " font-size: 11px;")
    set_ink(plain, "#909090", level="faint")
    assert hint.styleSheet() == "color: #af7e26; font-size: 11px;"
    before = plain.styleSheet()
    reapply_ink(root, "dark", status_only=True)
    assert hint.styleSheet() == f"color: {SPEC_AMBER}; font-size: 11px;"
    reapply_ink(root, "neutral", status_only=True)
    assert hint.styleSheet() == f"color: {NM_TEXT_MAIN}; font-size: 11px;"
    assert plain.styleSheet() == before
    reapply_ink(root, "light")
    assert "#af7e26" in hint.styleSheet()


def test_the_main_window_tells_its_status_lines():
    import inspect
    from ui.main_window import MainWindow
    src = inspect.getsource(MainWindow.apply_theme)
    assert "reapply_ink(self, _mode_now, status_only=True)" in src


def test_an_unknown_kind_is_refused(qapp):
    from ui.status_colours import set_status_ink
    with pytest.raises(KeyError):
        set_status_ink(QLabel(), "warning")


# ---- the notices -----------------------------------------------------------

def _contrast(a: str, b: str) -> float:
    from ui.tiff_preview import chip_contrast
    return chip_contrast(a, b)


def test_a_long_notice_reads_at_least_as_well_as_before():
    """The ratios of 4.3.134: 15.1:1 in Light and 11.5:1 in Dark for the
    notices, 10.46:1 for the bar over the preview."""
    from ui.status_colours import BAR_GROUND, BAR_INK, notice_colours
    light, dark = notice_colours("light"), notice_colours("dark")
    assert _contrast(light.body, light.ground) >= 15.1
    assert _contrast(dark.body, dark.ground) >= 11.53
    assert _contrast(BAR_INK, BAR_GROUND) >= 10.46
    assert light.frame == dark.frame == BAR_GROUND == SPEC_AMBER
    assert dark.body == TEXT_MAIN


@pytest.mark.parametrize("mode", ("light", "dark", "neutral"))
def test_the_check_before_printing_looks_like_print_chart(qapp, monkeypatch, mode):
    """It was a dark brown box with yellow text in Light, too."""
    from ui import theme
    from ui.dialogs.preflight_dialog import PreflightDialog
    from ui.status_colours import notice_colours, notice_qss
    monkeypatch.setattr(theme, "active_mode", lambda: mode)
    dlg = PreflightDialog([("Printer", "x")], ["Too large."], 1)
    box = [w for w in dlg.findChildren(QLabel) if "Too large." in w.text()][0]
    assert box.styleSheet() == notice_qss(mode)
    if mode != "neutral":
        look = notice_colours(mode)
        assert f"border: 1px solid {look.frame}" in box.styleSheet()
        assert f"color: {look.body}" in box.styleSheet()
    dlg.deleteLater()


def test_the_warning_box_of_print_chart_looks_like_the_other_notices():
    """`QLabel#warning` in Dark had its long text in amber."""
    from ui.status_colours import notice_colours
    from ui.styles import APP_STYLESHEET
    rule = re.search(r"QLabel#warning\s*\{(.*?)\}", APP_STYLESHEET, re.S).group(1)
    look = notice_colours("dark")
    assert f"background: {look.ground}; color: {look.body};" in rule
    assert f"border: 1px solid {look.frame};" in rule


@pytest.mark.parametrize("name", ("_project_exists_lbl",
                                  "_manual_project_exists_lbl"))
def test_the_project_exists_line_is_a_status_line(name):
    """It had the plain accent, and kept Light's answer in Neutral."""
    src = (UI / "tabs" / "tab_chart.py").read_text(encoding="utf-8")
    assert re.search(r"set_status_ink\(self\." + name + r',\s*"problem"', src)
    assert f"self.{name}.setStyleSheet" not in src


# ---- the review's places: an accent named directly is a status colour too --

_BY_NAME = re.compile(
    r"set_ink\([^)]*SPEC_(?:GREEN|AMBER|MAGENTA)"
    r"|banner_qss\(\s*(?:SPEC_|[\"']#)|_fg\": SPEC_")


def test_no_window_uses_an_accent_as_a_status_text_directly():
    found = [f"ui/{p.relative_to(UI).as_posix()}: {m.group(0)}"
             for p in sorted(UI.rglob("*.py")) if p.name != "status_colours.py"
             for m in _BY_NAME.finditer(p.read_text(encoding="utf-8"))]
    assert not found, (
        "Use set_status_ink, notice_qss or error_notice_qss of "
        "ui.status_colours:\n" + "\n".join(found))


@pytest.mark.parametrize("line", (
    'set_ink(exists_lbl, SPEC_MAGENTA, " font-size: 11px;")',
    'banner_qss(SPEC_AMBER, "rgba(255,180,45,0.12)", kind="warn")',
    'banner_qss("#ff4573", "rgba(255,69,115,0.12)", kind="error")',
    '"warn_fg": SPEC_AMBER,'))
def test_the_second_finder_sees_the_old_lines(line):
    assert _BY_NAME.search(line)


def _v4_profile(folder):
    from PIL import ImageCms
    data = bytearray(ImageCms.ImageCmsProfile(
        ImageCms.createProfile("sRGB")).tobytes())
    data[8] = 4
    path = folder / "Paper-v4.icc"
    path.write_bytes(bytes(data))
    return path


def test_profile_info_notices_follow_the_appearance(qapp, tmp_path):
    from core.settings import AppSettings
    from ui.dialogs.profile_info_dialog import ProfileInfoDialog
    from ui.status_colours import error_notice_qss, notice_qss
    dlg = ProfileInfoDialog(None, AppSettings())
    try:
        dlg.load_profile(_v4_profile(tmp_path))
        assert "ICC v4" in dlg._banner.text()
        for mode in ("light", "dark", "neutral", "light"):
            dlg.set_appearance(mode)
            assert dlg._banner.styleSheet() == notice_qss(mode)
        dlg.load_profile(tmp_path / "missing.icc")
        for mode in ("dark", "light"):
            dlg.set_appearance(mode)
            assert dlg._banner.styleSheet() == error_notice_qss(mode)
    finally:
        dlg.deleteLater()


def test_the_soft_proof_notice_looks_like_print_charts():
    from ui.dialogs import softproof_dialog as sp
    from ui.status_colours import notice_colours
    for mode, pal in (("light", sp._PALETTE_LIGHT), ("dark", sp._PALETTE_DARK)):
        look = notice_colours(mode)
        assert (pal["warn_fg"], pal["warn_bg"], pal["warn_bd"]) == (
            look.body, look.ground, look.frame)


def test_a_failed_update_check_does_not_turn_amber(qapp):
    from types import SimpleNamespace
    from PyQt6.QtWidgets import QLabel, QPushButton, QWidget
    from ui.dialogs.settings_dialog import SettingsDialog
    from ui.status_colours import set_status_ink, status_text_colour
    from ui.widgets import reapply_ink
    root = QWidget()
    label = QLabel(root)
    set_status_ink(label, "hint")
    SettingsDialog._on_update_failed(
        SimpleNamespace(_update_btn=QPushButton(root), _update_status=label),
        "no network")
    for mode in ("light", "dark"):
        reapply_ink(root, mode)
        assert status_text_colour("problem", mode) in label.styleSheet()


def test_the_notice_bars_first_style_is_valid():
    text = (UI / "tiff_preview.py").read_text(encoding="utf-8")
    assert not re.search(r'^\s*"[^"{]*\}\}"', text, re.M)
