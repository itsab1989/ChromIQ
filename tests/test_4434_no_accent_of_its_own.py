"""No window has an accent colour of its own (4.3.134).

Basti saw a window whose main button was "a blue that is not one of the app's five colours": the
measurement condition window, opened without an accent, filled its button in #5aa9e6. Every accent
in ui/ is one of the five in ui/styles.py; a window that is given none keeps the app's own
near-black or near-white fill.
"""
from __future__ import annotations

import ast
import os
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication  # noqa: E402

from ui.styles import TAB_COLORS  # noqa: E402

UI = Path(__file__).resolve().parents[1] / "ui"
#: The colours of the appearances themselves.
TOKENS = {"styles.py", "light_styles.py", "neutral_styles.py"}
#: (file, name): why it is not one of the five.
ALLOWED = {
    ("cr30_pictograms.py", "ACCENT_LIGHT"): "the ink of a drawing on white paper, not of a window",
}
HEX = re.compile(r"#[0-9a-fA-F]{6}")


def foreign(source: str) -> "set[tuple[str, str]]":
    """(name, colour) of every accent in *source* that is not one of the five."""
    five = {c.lower() for c in TAB_COLORS}
    pairs = []
    for x in ast.walk(ast.parse(source)):
        if isinstance(x, ast.Assign):
            pairs += [(getattr(t, "id", getattr(t, "attr", "")), x.value) for t in x.targets]
        elif isinstance(x, ast.AnnAssign):
            pairs.append((getattr(x.target, "id", getattr(x.target, "attr", "")), x.value))
        elif isinstance(x, ast.keyword):
            pairs.append((x.arg or "", x.value))
        elif isinstance(x, ast.arguments):
            plain = x.posonlyargs + x.args
            pairs += [(a.arg, v) for a, v in zip(plain[len(plain) - len(x.defaults):], x.defaults)]
            pairs += [(a.arg, v) for a, v in zip(x.kwonlyargs, x.kw_defaults) if v is not None]
    out = set()
    for name, value in pairs:
        # on_accent: the letters on an accent, black or white
        if "accent" not in name.lower() or "on_accent" in name.lower() or value is None:
            continue
        for v in ast.walk(value):
            if isinstance(v, ast.Constant) and isinstance(v.value, str):
                out |= {(name, c) for c in HEX.findall(v.value) if c.lower() not in five}
    return out


def test_no_window_has_an_accent_of_its_own():
    wrong = {}
    for p in sorted(UI.rglob("*.py")):
        if p.name in TOKENS:
            continue
        bad = {(n, c) for n, c in foreign(p.read_text(encoding="utf-8"))
               if (p.name, n) not in ALLOWED}
        if bad:
            wrong[str(p.relative_to(UI))] = sorted(bad)
    assert wrong == {}, "use one of the SPEC_ colours of ui/styles.py"


@pytest.mark.parametrize("code", [
    '_DEFAULT_ACCENT = "#5aa9e6"', 'class A:\n  ACCENT: str = "#1FB7C7"',
    'def f(self, accent: str = "#5aa9e6"): pass', 'def f(*, accent="#5aa9e6"): pass',
    'W(accent="#5aa9e6")', 'self._accent = x or "#5aa9e6"'])
def test_that_check_sees_each_form(code):
    assert foreign(code)


#: The blue of the Light appearance's own sheet, on whatever no window tints.
LIGHT_BLUE = "#2979ff"
#: Windows with ticks, fields or pulldowns and no colour for them of their own: the window they
#: open over has one, and Qt hands its sheet down to them.
TINTED_BY_THEIR_OPENER = {
    "BuiltinPresetsShownDialog": "Create Chart", "PresetVerificationDialog": "Create Chart",
    "PreflightDialog": "Print and Measure", "FD9Setup": "Measure",
    "_WaitsForAChoice": "Measure", "ScannerAdvancedDialog": "Build Profile with Scanner or Camera",
    "_InstallNameDialog": "Build Profile and the tools that install a profile",
    "_AddPatchesDialog": "a _NewChartDialog, which has its own",
    **{n: "a _ToolDialogBase, which has its own" for n in (
        "AverageMeasurementsDialog", "MergeMeasurementsDialog", "I1ProfilerToTi3Dialog",
        "I1ProfilerToTi1Dialog", "VerifyAgainstReferenceDialog", "VerifyProfileDialog")},
}
CONTROL = re.compile(r"\b\w*(?:CheckBox|RadioButton|LineEdit|ComboBox|SpinBox)\(")
TINT = re.compile(r"neutral_controls_qss|indicator:checked|QComboBox:focus")


def test_no_window_leaves_its_ticks_and_fields_to_the_light_sheets_blue():
    """`ui/light_styles.py` ticks, chosen radio buttons and focus rings in a blue that is none of
    the five. Every window puts its accent over it, or opens over one that does."""
    from ui import light_styles
    assert light_styles.ACCENT_BLUE == LIGHT_BLUE
    blue = set()
    for p in sorted(UI.rglob("*.py")):
        source = p.read_text(encoding="utf-8")
        if p.name != "light_styles.py":
            code = "\n".join(ln for ln in source.splitlines() if not ln.lstrip().startswith("#"))
            assert f'"{LIGHT_BLUE}"' not in code.lower(), p.name
        for x in ast.walk(ast.parse(source)):
            if not (isinstance(x, ast.ClassDef) and any(
                    "Dialog" in ast.unparse(b) or "QMessageBox" in ast.unparse(b) for b in x.bases)):
                continue
            body = ast.get_source_segment(source, x)
            if CONTROL.search(body) and not TINT.search(body):
                blue.add(x.name)
    assert blue - set(TINTED_BY_THEIR_OPENER) == set(), "give the window neutral_controls_qss(accent)"


@pytest.mark.parametrize("mode", ["light", "dark", "neutral"])
@pytest.mark.parametrize("accent", ["", TAB_COLORS[2]], ids=["none", "green"])
def test_the_chosen_condition_wears_the_windows_accent(mode, accent, monkeypatch):
    """Painted, with nothing behind it that could lend it a colour."""
    from PyQt6.QtGui import QColor

    from ui import theme
    from ui.dialogs.cxf_condition_dialog import CxfConditionDialog
    app = QApplication.instance() or QApplication([])
    assert app is not None
    monkeypatch.setattr(theme, "active_mode", lambda: mode)
    sheets = {"light": "light_styles", "dark": "styles", "neutral": "neutral_styles"}
    import importlib
    mod = importlib.import_module("ui." + sheets[mode])
    sheet = next(v for n, v in vars(mod).items()
                 if n.endswith("STYLESHEET") and isinstance(v, str))
    conds = SimpleNamespace(available=["M0", "M1"], preselect="M1", selected=None, selected_raw="")
    dlg = CxfConditionDialog(None, "a.mxf", conds, accent)
    try:
        dlg.setStyleSheet(sheet + dlg.styleSheet())       # the application's sheet lies under it
        image = dlg._radios["M1"].grab().toImage()
        seen = {image.pixelColor(x, y).name() for x in range(20) for y in range(image.height())}
        assert LIGHT_BLUE not in seen
        want = accent or ("#1c1b18" if mode == "light" else "#d0d0d0")
        assert QColor(theme.accent_for(want, mode)).name() in seen
    finally:
        dlg.deleteLater()


def test_the_condition_window_without_an_accent_wears_the_apps_own_fill():
    app = QApplication.instance() or QApplication([])
    assert app is not None
    from ui.dialogs.cxf_condition_dialog import CxfConditionDialog
    conds = SimpleNamespace(available=["M0", "M1"], preselect="M1", selected=None, selected_raw="")
    plain = CxfConditionDialog(None, "a.mxf", conds)
    green = CxfConditionDialog(None, "a.mxf", conds, TAB_COLORS[2])
    try:
        assert "background" not in plain._go.styleSheet()
        assert TAB_COLORS[2] in green._go.styleSheet()
    finally:
        plain.deleteLater()
        green.deleteLater()
