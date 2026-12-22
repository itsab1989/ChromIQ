"""Every window of ChromIQ opens centred on the main window (4.3.120).

Basti, 2026-12-22: "yes fix the window positions in 4.3.120". The rule and its exceptions:
docs/design/window_positions.md. Measured before: windows 60 to 80 px too low (they take their
size after Qt has centred them, and grow downward only), one in the screen's top left corner, the
measurement report in the middle of the SCREEN.

WHAT CATCHES A NEW WINDOW, AND WHAT DOES NOT.

* A new QDialog CLASS in ui/: the probe opens every one it finds. If yours grows while it is
  shown, end its first sizing with ``ui.window_place.open_centred``. A class the probe cannot
  build is red too, until it is given what it needs or is listed with a reason in
  ``tests/helpers/window_place_exceptions.py``.
* A window BUILT INSIDE A METHOD (about 200 of them): the probe opens a sample of nine from the
  Measure, Build and Check tabs. For all others, new ones included, only the source is checked:
  no function moves the window it builds, and one that resizes it later, while it is open, places
  it again. Qt centres every other one. A place set in a way that check cannot see (through a
  helper that is handed the window) is NOT caught.
"""
from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QPoint, QRect, QSize, Qt  # noqa: E402
from PyQt6.QtWidgets import (QApplication, QDialog, QMainWindow,  # noqa: E402
                             QWidget)

from tests.helpers.window_place_exceptions import NOT_OPENED  # noqa: E402
from ui import window_place as P  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
#: Qt's own centring allows for a frame it does not know yet (about 10 px).
TOLERANCE = P.SLACK
SCREENS = {"screens": [
    {"name": n, "x": x, "y": 0, "width": w, "height": h, "logicalDpi": 96,
     "logicalBaseDpi": 96, "dpr": 1}
    for n, x, w, h in (("A", 0, 1728, 1117), ("B", 1728, 1920, 1080))]}


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture(scope="module")
def opened(tmp_path_factory):
    work = tmp_path_factory.mktemp("window-place")
    (work / "screens.json").write_text(json.dumps(SCREENS), encoding="utf-8")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen:configfile=screens.json",
               PYTHONIOENCODING="utf-8")
    try:
        done = subprocess.run(
            [sys.executable, str(ROOT / "tests/helpers/window_place_probe.py"), str(work)],
            cwd=work, env=env, capture_output=True, timeout=600)
    except subprocess.TimeoutExpired:
        pytest.fail("the probe did not finish in 10 minutes")
    text = done.stdout.decode("utf-8", errors="replace")
    lines = [ln for ln in text.splitlines() if ln.startswith("RESULT ")]
    assert lines, (done.returncode, text[-2000:],
                   done.stderr.decode("utf-8", errors="replace")[-3000:])
    out = json.loads(lines[0][7:])
    assert out["screens"] == 2
    return out


def test_every_window_class_could_be_opened(opened):
    assert opened["failed"] == {}
    assert len(opened["first"]) >= 50
    assert len([n for n in opened["first"] if n.startswith(("Measure:", "Build:", "Check:"))]) == 9
    assert len([n for n in opened["bottom right"] if "preview folded" in n]) >= 2
    for name, reason in NOT_OPENED.items():
        assert len(reason) > 30, name


PLACES = ["first", "second", "bottom right", "top left"]


@pytest.mark.parametrize("screen", PLACES)
def test_every_window_is_there_at_once(opened, screen):
    """Not only after the late check for a window that grew: the person would see it jump."""
    late = {n: w["soon"] for n, w in opened[screen].items()
            if max(abs(v) for v in w["soon"]) > TOLERANCE}
    assert late == {}


@pytest.mark.parametrize("screen", PLACES)
def test_every_window_is_centred_on_the_main_window(opened, screen):
    wrong = {}
    for name, w in opened[screen].items():
        off = [w["at"][0] - w["want"][0], w["at"][1] - w["want"][1]]
        if max(abs(v) for v in off) > TOLERANCE:
            wrong[name] = off
    assert wrong == {}, f"not centred on the main window (px off): {wrong}"


@pytest.mark.parametrize("screen", PLACES)
def test_every_window_is_on_the_main_windows_screen(opened, screen):
    """Also with the main window partly off the screen, and also after "Show 3D preview" has made
    "Add patches" 600 px wider ("bottom right" and "top left")."""
    s = SCREENS["screens"][screen == "second"]
    area = QRect(s["x"], s["y"], s["width"], s["height"]).adjusted(-2, -2, 2, 2)
    out = {n: w["at"] for n, w in opened[screen].items()
           if not area.contains(QRect(*w["at"]))}
    assert out == {}


@pytest.mark.parametrize("screen", ["first", "second"])
def test_a_window_the_person_moved_stays_there(opened, screen):
    assert [n for n, w in opened[screen].items() if not w["stays"]] == []


# ---- the helper itself -----------------------------------------------------------------------

AREA = QRect(0, 34, 1728, 1083)


@pytest.mark.parametrize("size, home, area, want", [
    # centred
    ((400, 300), (640, 190, 1000, 740), AREA, (940, 410)),
    # the main window partly off the right edge: moved only as far as needed
    ((600, 400), (1400, 200, 1000, 740), AREA, (1128, 370)),
    # too tall to be centred: down to the lower edge, no further
    ((400, 1000), (640, 400, 1000, 740), AREA, (940, 117)),
    # taller than the screen: the title bar stays reachable
    ((400, 1300), (640, 190, 1000, 740), AREA, (940, 34)),
    # a second monitor to the LEFT of the first (negative co-ordinates)
    ((400, 300), (-1800, 100, 1000, 740), QRect(-1920, 0, 1920, 1080), (-1500, 320)),
])
def test_the_spot(size, home, area, want):
    got = P.spot(QSize(*size), QRect(*home), area)
    assert (got.x(), got.y()) == want


def test_a_window_that_grows_later_stays_on_the_screen(qapp):
    area = qapp.primaryScreen().availableGeometry()
    dlg = QDialog()
    dlg.resize(200, 150)
    dlg.show()
    try:
        # about its middle, moved in at the edge
        dlg.move(area.right() - 230, area.y() + 200)
        middle = dlg.frameGeometry().center()
        dlg.resize(500, 150)
        P.grow_about(dlg, middle)
        assert area.contains(dlg.frameGeometry())
        assert dlg.frameGeometry().right() >= area.right() - 1
        # where it stands: moved only when a part of it is off the screen
        dlg.move(area.x() + 40, area.y() + 60)
        dlg.resize(500, 200)
        P.keep_on_screen(dlg)
        assert dlg.pos() == QPoint(area.x() + 40, area.y() + 60)
        dlg.move(area.x() + 40, area.bottom() - 220)
        dlg.resize(500, 400)
        P.keep_on_screen(dlg)
        assert area.contains(dlg.frameGeometry())
    finally:
        dlg.close()
        dlg.deleteLater()


def test_a_minimised_main_window_is_no_home(qapp):
    """Its frame is somewhere, but the person does not see it there."""
    main = QMainWindow()
    main.show()
    dlg = QDialog(main)
    try:
        assert P.home_window(dlg) is main
        main.showMinimized()
        qapp.processEvents()
        assert main.isMinimized() and main.isVisible()
        assert P.home_window(dlg) is not main
    finally:
        dlg.deleteLater()
        main.close()
        main.deleteLater()


# ---- windows built inside a method: the source -----------------------------------------------

MOVERS = {"move", "setGeometry"}
GROWERS = {"resize", "adjustSize", "setFixedSize", "setFixedHeight", "setFixedWidth"}
PLACERS = {"open_centred", "centre_now", "grow_about", "keep_on_screen"}


def _calls(node):
    """(receiver, method, line) of every ``name.method(...)`` under *node*."""
    for x in ast.walk(node):
        if (isinstance(x, ast.Call) and isinstance(x.func, ast.Attribute)
                and isinstance(x.func.value, ast.Name)):
            yield x.func.value.id, x.func.attr, x.lineno


def _name(call) -> str:
    f = call.func
    return f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""


def misplaced(source: str) -> "tuple[int, list[str]]":
    """(the windows built inside a function of *source*, what breaks the rule there)."""
    built, wrong = set(), []
    for f in ast.walk(ast.parse(source)):
        if not isinstance(f, ast.FunctionDef):
            continue
        boxes = {t.id for x in ast.walk(f)
                 if isinstance(x, ast.Assign) and isinstance(x.value, ast.Call)
                 and _name(x.value).endswith(("Dialog", "MessageBox"))
                 for t in x.targets if isinstance(t, ast.Name)}
        built |= {(f.name, b) for b in boxes}
        wrong += [f"{f.name}, line {line}: {who}.{what}()" for who, what, line in _calls(f)
                  if who in boxes and what in MOVERS]
        for g in ast.walk(f):
            if g is f or not isinstance(g, (ast.FunctionDef, ast.Lambda)):
                continue
            placed = any(isinstance(x, ast.Call) and _name(x) in PLACERS for x in ast.walk(g))
            wrong += [f"{f.name}, line {line}: {who}.{what}() while it is open, not placed again"
                      for who, what, line in _calls(g)
                      if who in boxes and what in GROWERS and not placed]
    return len(built), sorted(set(wrong))


def test_no_method_moves_or_grows_a_window_it_builds():
    n, wrong = 0, {}
    for p in sorted((ROOT / "ui").rglob("*.py")):
        built, bad = misplaced(p.read_text(encoding="utf-8"))
        n += built
        if bad:
            wrong[str(p.relative_to(ROOT))] = bad
    assert wrong == {}, ("use ui.window_place (open_centred when it opens, keep_on_screen or "
                         f"grow_about when it grows later): {wrong}")
    assert n > 150


def test_that_source_check_sees_both_faults():
    moved = "def f(self):\n    dlg = QDialog(self)\n    dlg.move(0, 0)\n    dlg.exec()\n"
    grown = ("def f(self):\n    box = QMessageBox(self)\n    def g():\n"
             "        box.resize(9, 9)\n{}    box.exec()\n")
    assert misplaced(moved)[1] and misplaced(grown.format(""))[1]
    assert misplaced(grown.format("        keep_on_screen(box)\n")) == (1, [])


def _pump(qapp, ms):
    from PyQt6.QtTest import QTest
    QTest.qWait(ms)


def test_a_window_that_grows_is_centred_again_but_not_once_moved(qapp):
    main = QMainWindow()
    main.setCentralWidget(QWidget())
    main.setGeometry(100, 60, 600, 600)
    main.show()
    try:
        for moved in (False, True):
            dlg = QDialog(main)
            dlg.resize(200, 100)
            dlg.show()
            P.open_centred(dlg)
            if moved:
                dlg.move(5, 5)
            dlg.resize(200, 400)
            _pump(qapp, P.SETTLE_MS + 80)
            if moved:
                assert dlg.pos() == QPoint(5, 5)
            else:
                at = P.spot(dlg.frameGeometry().size(), main.frameGeometry(),
                            main.screen().availableGeometry())
                assert (dlg.pos() - at).manhattanLength() <= 2
                # and only once: hidden, moved away and shown again it stays
                dlg.move(7, 9)
                P.open_centred(dlg)
                _pump(qapp, P.SETTLE_MS + 80)
                assert dlg.pos() == QPoint(7, 9)
            dlg.close()
            dlg.deleteLater()
    finally:
        main.close()
        main.deleteLater()


def test_a_clamp_before_the_window_is_shown_does_not_take_its_place(qapp):
    """A move before the show tells Qt "the person placed it": no centring at all, and the window
    came up in the corner of the screen."""
    from ui.widgets import WorkAreaClamped

    class Win(WorkAreaClamped, QDialog):
        pass
    main = QMainWindow()
    main.show()
    dlg = Win(main)
    try:
        dlg.resize(300, 200)
        dlg._keep_inside_the_work_area()
        assert not dlg.testAttribute(Qt.WidgetAttribute.WA_Moved)
    finally:
        dlg.deleteLater()
        main.close()
        main.deleteLater()


def test_the_helper_never_raises_or_activates_a_window():
    src = (ROOT / "ui/window_place.py").read_text(encoding="utf-8")
    code = "\n".join(ln.split("#")[0] for ln in src.splitlines())
    for word in (".raise_(", ".activateWindow(", ".setFocus("):
        assert word not in code
