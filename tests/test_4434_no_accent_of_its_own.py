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
