"""Text on a button filled in the window's accent: white in Light, near-black
in Dark, ON_ACTION in Neutral, in every window (Basti, 2026-12-31).

The five tabs did that and the pop-ups and tool windows did not, because five
places wrote the colour down for themselves. ``ui.widgets.primary_label`` is
the one place now: the first half of this file walks every helper that fills a
button through the three appearances, the second half finds a label colour
written down beside an accent fill anywhere in ``ui/``.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QDialog, QPushButton, QVBoxLayout

from ui import light_styles, neutral_styles, styles, theme
from ui.styles import SPEC_AMBER, SPEC_GREEN, TAB_COLORS
from ui.widgets import primary_label

MODES = ("light", "dark", "neutral")
RULE = {"light": "#ffffff", "dark": "#0a0a0a",
        "neutral": neutral_styles.NM_ON_ACTION}
UI = Path(__file__).resolve().parent.parent / "ui"


@pytest.fixture(params=MODES)
def mode(request, monkeypatch):
    """The appearance on screen, and the one the settings name."""
    monkeypatch.setattr(theme, "active_mode", lambda *_a: request.param)
    monkeypatch.setattr(theme, "resolve_mode", lambda _s: request.param)
    return request.param


def rules(qss: str) -> "dict[str, dict[str, str]]":
    """Every selector of *qss* with what its rules say, the later one last."""
    out: dict = {}
    qss = re.sub(r"/\*.*?\*/", "", qss, flags=re.S)
    for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", qss):
        said = {k.strip(): v.strip() for k, _c, v in
                (line.partition(":") for line in body.split(";")) if v.strip()}
        for one in selectors.split(","):
            out.setdefault(one.strip(), {}).update(said)
    return out


def assert_the_rule(qss: str, mode: str, accent: str,
                    selector: str = "QPushButton") -> None:
    """*selector* is filled in *accent* with the label of *mode*, and neither
    the pointer nor a press changes that label."""
    said = rules(qss)
    assert said[selector]["background"] == theme.accent_for(accent, mode)
    assert said[selector]["color"] == RULE[mode]
    for state in (":hover", ":pressed"):
        assert said.get(selector + state, {}).get("color", RULE[mode]) == RULE[mode]


def test_the_rule(mode):
    assert primary_label(mode) == primary_label() == RULE[mode]


@pytest.mark.parametrize("accent", TAB_COLORS)
def test_the_default_button(mode, accent):
    assert_the_rule(theme.default_button_qss(accent, mode), mode, accent,
                    "QPushButton:default")


@pytest.mark.parametrize("accent", TAB_COLORS)
def test_the_main_button_of_a_pop_up(qtbot, mode, accent):
    from ui.widgets import tint_dialog_primary
    dlg = QDialog()
    qtbot.addWidget(dlg)
    btn = QPushButton("Resume", dlg)
    btn.setObjectName("primary")
    tint_dialog_primary(dlg, accent)
    assert_the_rule(btn.styleSheet(), mode, accent)


def test_close_this_project(qtbot, mode):
    from ui.widgets import accent_message_box_button
    btn = QPushButton("Close project")
    qtbot.addWidget(btn)
    accent_message_box_button(btn)
    assert_the_rule(btn.styleSheet(), mode, TAB_COLORS[0])


def test_the_patch_set_editor_and_the_scanner_picture_window(mode):
    from ui.dialogs.patch_editor_layout import main_button_qss
    from ui.dialogs.scanin_dialog import _done_button_qss
    assert_the_rule(main_button_qss(mode), mode, TAB_COLORS[0])
    assert_the_rule(_done_button_qss(mode), mode, SPEC_GREEN)


@pytest.mark.parametrize("module, name", [
    ("devicelink_dialog", "DeviceLinkDialog"),
    ("devicelink_apply_dialog", "DeviceLinkApplyDialog"),
    ("scanin_target_dialog", "ScaninTargetDialog"),
    ("scanin_dialog", "ScannerProfileDialog"),
    ("bw_pictures_dialog", "BwPicturesDialog"),
])
def test_a_tool_window_s_main_button(qtbot, mode, module, name):
    """The real method on a stand-in: the windows themselves are heavy."""
    import importlib
    from types import SimpleNamespace
    cls = getattr(importlib.import_module(f"ui.dialogs.{module}"), name)
    btn = QPushButton("Run")
    qtbot.addWidget(btn)
    cls._style_primary_button(
        SimpleNamespace(_run_btn=btn, _build_row_qss=lambda: ""), mode)
    said = rules(btn.styleSheet())
    accent = next(c for c in TAB_COLORS + (neutral_styles.NM_ACTION,)
                  if c == said["QPushButton"]["background"])
    assert_the_rule(btn.styleSheet(), mode, accent)
    # greyed: its own quiet label, never the rule's
    assert said["QPushButton:disabled"]["color"] != RULE[mode]


@pytest.mark.parametrize("module", ["project_picker", "name_prompt"])
def test_the_chosen_project(qtbot, mode, module):
    import importlib
    dlg = QDialog()
    qtbot.addWidget(dlg)
    importlib.import_module(f"ui.dialogs.{module}")._wear_the_tab_accent(
        dlg, SPEC_AMBER)
    assert_the_rule(dlg.styleSheet(), mode, SPEC_AMBER, "QListWidget::item:selected")
    assert rules(dlg.styleSheet())["QListWidget"]["selection-color"] == RULE[mode]


# ------------------------------------------------- switched, greyed, no accent
@pytest.mark.parametrize("first", MODES)
@pytest.mark.parametrize("then", MODES)
def test_the_label_follows_a_look_switched_while_the_window_is_open(
        qtbot, monkeypatch, first, then):
    from ui.dialogs.project_picker import _wear_the_tab_accent
    from ui.widgets import (accent_message_box_button, fit_button_width,
                            restyle_for_mode, tint_dialog_primary)

    def window(look):
        monkeypatch.setattr(theme, "active_mode", lambda *_a: look)
        monkeypatch.setattr(theme, "resolve_mode", lambda _s: look)
        dlg = QDialog()
        qtbot.addWidget(dlg)
        col = QVBoxLayout(dlg)
        tinted, box = QPushButton("Choose", dlg), QPushButton("Close project", dlg)
        tinted.setObjectName("primary")
        for b in (tinted, box):
            col.addWidget(b)
        tint_dialog_primary(dlg, SPEC_AMBER)
        accent_message_box_button(box)
        fit_button_width(box)
        _wear_the_tab_accent(dlg, SPEC_AMBER)
        return dlg, tinted, box
    switched, fresh = window(first), window(then)
    restyle_for_mode(switched[0], then)
    for a, b in zip(switched, fresh):
        assert rules(a.styleSheet()) == rules(b.styleSheet())
    assert "min-width" in switched[2].styleSheet()


def test_a_greyed_pop_up_button_is_quiet(qtbot, mode):
    """Only a button that can be pressed has the rule's label; greyed, it has
    the grey of the tabs' main button (Neutral: as it always was)."""
    from ui.widgets import tint_dialog_primary
    dlg = QDialog()
    qtbot.addWidget(dlg)
    btn = QPushButton("Install", dlg)
    btn.setObjectName("primary")
    tint_dialog_primary(dlg, SPEC_AMBER)
    want = {"light": "#a8a4a0", "dark": "#484848",
            "neutral": neutral_styles.NM_ON_ACTION}[mode]
    assert rules(btn.styleSheet())["QPushButton:disabled"]["color"] == want


def _contrast(a: str, b: str) -> float:
    def lum(c):
        def lin(v):
            return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
        q = QColor(c)
        return (0.2126 * lin(q.redF()) + 0.7152 * lin(q.greenF())
                + 0.0722 * lin(q.blueF()))
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


@pytest.mark.parametrize("sheet", [light_styles.LIGHT_STYLESHEET, styles.APP_STYLESHEET,
                                   neutral_styles.NEUTRAL_STYLESHEET], ids=MODES)
@pytest.mark.parametrize("selector", ["QPushButton#primary", "QPushButton:default"])
def test_a_fill_without_an_accent_keeps_its_own_readable_label(sheet, selector):
    """The application's own fill is black in Light and white in Dark: white
    text by the rule above would vanish on the second."""
    said = rules(sheet)
    label = said[selector]["color"]
    for state in ("", ":hover"):
        fill = said[selector + state]["background"]
        assert _contrast(label, fill) >= 7, (selector + state, label, fill)


# --------------------------------------------- nobody writes the colour down
#: The colours a label on a fill can have, as they are usually written.
LITERAL = re.compile(r"(?i)(?<![\w#])(?:#(?:fff|ffffff|000|000000|0a0a0a|101010"
                     r"|111|111111|121212|f4f4f4)|white|black)(?![\w-])")
#: Something filled with an accent: the name of the value says so.
ACCENT = re.compile(r"(?i)accent|SPEC_|TAB_COLOR|_acc\b")
#: What a label colour is called.
LABEL = re.compile(r"(?i)^(?:on_\w+|\w*label|\w*text|fg|ink|text\w*)$")

#: (file, function or "") -> why a literal label colour stands there.
ALLOWED = {
    ("styles.py", ""):
        "the dark sheet's own near-white button (FALLBACK_LABEL) and the "
        "highlighted line of drop-down lists, which the owner left as it is",
    ("light_styles.py", ""):
        "the same two in the light sheet: the near-black button, the lists",
    ("welcome_dialog.py", "__init__"):
        "the numbered step circles of the welcome window are no buttons; the "
        "owner left them as they are",
    ("settings_dialog.py", "_apply_indicator_theme"):
        "OK and Restore Factory Defaults have the application's black and "
        "white fill, no accent",
}


def _text(node) -> str:
    """The text of a string expression, each value in it as ``<source>``."""
    if isinstance(node, ast.Constant):
        return node.value if isinstance(node.value, str) else ""
    if isinstance(node, ast.JoinedStr):
        return "".join(f"<{ast.unparse(v.value)}>" if isinstance(v, ast.FormattedValue)
                       else _text(v) for v in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _text(node.left) + _text(node.right)
    return ""


def written_down(source: str) -> "set[tuple[str, str]]":
    """(function, what) for every label colour written beside an accent fill:

    * in a style sheet, a rule with a computed fill and a literal ``color``;
    * a literal given to a name such as ``label`` or ``on_accent`` in a
      function that also uses an accent, or in a table that has one."""
    found = set()

    def names(scope, node, where):
        pairs = []
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Tuple) and isinstance(node.value, ast.Tuple):
                    pairs += list(zip(t.elts, node.value.elts))
                else:
                    pairs.append((t, node.value))
            pairs = [(getattr(t, "id", getattr(t, "attr", "")), v) for t, v in pairs]
        elif isinstance(node, ast.Dict):
            pairs = [(k.value, v) for k, v in zip(node.keys, node.values)
                     if isinstance(k, ast.Constant) and isinstance(k.value, str)]
            scope = node
        for name, value in pairs:
            if (LABEL.match(name) and ACCENT.search(ast.unparse(scope))
                    and any(isinstance(c, ast.Constant) and isinstance(c.value, str)
                            and LITERAL.fullmatch(c.value.strip())
                            for c in ast.walk(value))):
                found.add((where, f"{name} = {ast.unparse(value)}"))

    def walk(node, scope, where):
        for child in ast.iter_child_nodes(node):
            inner, at = scope, where
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                inner, at = child, child.name
            names(inner, child, at)
            for body in re.findall(r"\{([^{}]*)\}", _text(child)):
                colour = re.search(r"(?:^|[;\s])color:\s*([^;]+)", body)
                if (re.search(r"background(?:-color)?:\s*<", body) and colour
                        and LITERAL.search(re.sub(r"<[^>]*>", "", colour.group(1)))):
                    found.add((at, body.strip()))
            walk(child, inner, at)
    tree = ast.parse(source)
    walk(tree, tree, "")
    return found


def test_the_search_finds_what_used_to_be_there():
    """The five spellings of the colour this file is about, as they were."""
    for was in (
        'def f(c):\n    return f"QPushButton {{ background: {c}; color: white; }}"',
        'def f():\n    c = accent_for(SPEC_CYAN)\n'
        '    text = "#ffffff" if light else primary_label(mode)',
        'P = {"on_accent": "white", "accent": SPEC_VIOLET}',
        'def f(accent):\n    on_accent = ("#0a0a0a" if bright else "#ffffff")',
        'def f():\n    color = TAB_COLORS[0]\n    primary_text = "#ffffff"',
    ):
        assert written_down(was), was
    for fine in (
        'def f(c):\n    return f"QPushButton {{ background: {c}; color: {primary_label()}; }}"',
        'def f():\n    c = accent_for(SPEC_CYAN)\n    text = primary_label(mode)',
        'def f():\n    ground = "#ffffff"',
    ):
        assert not written_down(fine), fine


def test_no_window_writes_the_label_colour_down():
    wrong, used = {}, set()
    for p in sorted(UI.rglob("*.py")):
        for where, what in sorted(written_down(p.read_text(encoding="utf-8"))):
            if (p.name, where) in ALLOWED:
                used.add((p.name, where))
            else:
                wrong.setdefault(str(p.relative_to(UI)), []).append((where, what))
    assert wrong == {}, "ask ui.widgets.primary_label for it"
    assert used == set(ALLOWED), "an exception nobody needs any more"
