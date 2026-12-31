"""A gamut too large for ArgyllCMS's fixed start view starts further back (4.3.143).

ProPhoto was cut off at the top and the bottom when its view opened and after
RESET VIEW. A gamut that fits keeps ArgyllCMS's view exactly, the pages of A, B
and both keep one scale, and a view the user has moved is left alone. The real
page runs in a process of its own.
"""
from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys

import pytest

from tests.test_the_3d_views_are_sharp import ROOT, colverify_page, software_webgl
from workflow.gamut_viewer import _patch_html, start_uncut

PRINTER = "-68 -52 10 75 98 20 0 0 46 0 0 -42"
PROPHOTO = "-187 -172 10 145 172 0 0 0 50 0 0 -50"

_PAGE = r'''
import json, sys
from PyQt6.QtCore import QTimer, QUrl
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QApplication
app = QApplication(["x"])
view = QWebEngineView()
view.resize(450, 300)
view.show()
ASK = """(function(){var x=document.querySelector('x3d');
if(!x||!x.runtime||!x.runtime.canvas||!x.runtime.canvas.gl||!x.runtime.canvas.doc._viewarea||!document.querySelector('viewpoint')._x3domNode)return '';
var v=x.runtime.canvas.doc._viewarea,e=v._scene.getViewpoint(),m=v.getWCtoCCMatrix(),X=0,Y=0;
document.querySelectorAll('coordinate').forEach(function(c){var p=c.getAttribute('point').trim().split(/[\\s,]+/).map(Number);
for(var i=0;i+2<p.length;i+=3){var q=m.multFullMatrixPnt(new x3dom.fields.SFVec3f(p[i],p[i+1],p[i+2]));X=Math.max(X,Math.abs(q.x));Y=Math.max(Y,Math.abs(q.y));}});
return JSON.stringify({z:e._vf.position.z,from:-e._viewMatrix._23,reach:Math.max(X,Y),moved:window._chromiqAway?window._chromiqAway():null});})()"""
TURN = """(function(){var v=document.querySelector('x3d').runtime.canvas.doc._viewarea;
v.onMousePress(100,100,1);v.onDrag(150,120,1);v.onMouseRelease(150,120,0,1);})()"""
RESET = "document.querySelector('x3d').runtime.resetView()"
steps = json.loads(sys.argv[1])
out = []
tries = [0]
def step():
    if not steps:
        print("ANSWER", json.dumps(out), flush=True)
        import os; os._exit(0)
    what, value = steps.pop(0)
    tries[0] = 0
    if what == "load":
        view.setUrl(QUrl.fromLocalFile(value))
    elif what == "size":
        view.resize(*value)
    else:
        view.page().runJavaScript({"turn": TURN, "reset": RESET}[what])
    QTimer.singleShot(1800 if what == "reset" else 900, ask)
def ask():
    view.page().runJavaScript(ASK, heard)
def heard(answer):
    tries[0] += 1
    if not answer and tries[0] < 60:
        QTimer.singleShot(250, ask)
        return
    out.append(json.loads(answer) if answer else None)
    if out[-1] is None:
        steps.clear()
    step()
QTimer.singleShot(0, step)
QTimer.singleShot(90000, app.quit)
app.exec()
'''


@pytest.fixture
def pages(tmp_path):
    """The gamuts of a wide colour space and of a printer, and both together."""
    base = colverify_page(tmp_path)
    text = re.sub(r"<Shape>(?:(?!</Shape>).)*?<Coordinate\b.*?</Shape>", "",
                  base.read_text(encoding="utf-8"), flags=re.DOTALL)

    def shape(points):
        return ("<Shape><Appearance><Material diffuseColor='1 0 0'></Material></Appearance>"
                "<IndexedFaceSet coordIndex='0 1 2 -1 0 1 3 -1'>"
                f"<Coordinate point='{points}'></Coordinate></IndexedFaceSet></Shape>")
    made = {}
    for name, gamuts in (("wide", [PROPHOTO]), ("printer", [PRINTER]),
                         ("both", [PROPHOTO, PRINTER])):
        made[name] = base.with_name(f"{name}.x3d.html")
        made[name].write_text(text.replace(
            "</Scene>", "".join(map(shape, gamuts)) + "</Scene>"), encoding="utf-8")
        _patch_html(made[name], themed=False)
    return made


def _walk(pages, *steps) -> list[dict]:
    done = subprocess.run(
        [sys.executable, "-c", _PAGE, json.dumps(
            [(w, str(pages[v]) if w == "load" else v) for w, v in steps])],
        env=software_webgl(), cwd=ROOT, capture_output=True, text=True,
        encoding="utf-8", timeout=300)
    said = [ln for ln in done.stdout.splitlines() if ln.startswith("ANSWER ")]
    assert said, f"the page did not finish: {done.stderr[-1500:]}"
    answers = json.loads(said[0][7:])
    if answers[0] is None:
        pytest.skip("no WebGL here: x3dom could not draw")
    return answers


def test_a_wide_gamut_starts_whole_and_all_three_views_at_one_scale(pages):
    start_uncut(pages["wide"])                  # as the panel gets them:
    start_uncut(pages["wide"], pages["printer"], pages["both"])     # one, then all
    a, both, b, reset, low, high, turned, larger, again = _walk(
        pages, ("load", "wide"), ("load", "both"), ("load", "printer"),
        ("reset", 0), ("size", (320, 400)), ("size", (450, 300)),
        ("turn", 0), ("size", (300, 400)), ("reset", 0))
    assert .85 < a["reach"] < 1 and .85 < both["reach"] < 1
    assert a["z"] == both["z"] == b["z"] == reset["z"] > 340
    assert reset["from"] == pytest.approx(reset["z"], abs=.01)
    # taller than wide: further back, and the same again as before
    assert low["from"] > high["from"] == pytest.approx(b["from"], abs=.01)
    # turned by hand: a resize moves nothing, RESET VIEW fits it again
    assert not high["moved"] and turned["moved"] == turned["z"] == larger["z"]
    assert again["z"] > larger["z"] and not again["moved"]


def test_a_gamut_that_fits_keeps_argylls_view(pages):
    start_uncut(pages["printer"])
    for seen in _walk(pages, ("load", "printer"), ("reset", 0), ("size", (900, 500))):
        assert seen["z"] == 340 and seen["from"] == pytest.approx(340, abs=1e-3)
        assert seen["reach"] < 1


def test_the_points_that_decide_are_enough(tmp_path):
    """Only the outermost points go into the page; none that matters is lost."""
    page = tmp_path / "g.x3d.html"
    at = [(math.cos(i) * (i % 97), math.sin(i * 1.7) * (i % 89), i % 101 - 50)
          for i in range(600)]
    page.write_text("<head></head><Coordinate point='%s'></Coordinate>"
                    % ", ".join("%f %f %f" % p for p in at), encoding="utf-8")
    start_uncut(page)
    start_uncut(page)
    text = page.read_text(encoding="utf-8")
    assert text.count("chromiq-start") == 1
    reach = json.loads(re.search(r"_chromiqReach = (\{.*\});", text)[1])
    assert len(reach["across"]) < 60
    for side, axis in (("across", 0), ("up", 1)):
        for slope in (.3, .4142, 1, 3):
            assert max(f + o / slope for o, f in reach[side]) == pytest.approx(
                max(p[2] + abs(p[axis]) / slope for p in at), abs=.1)


def test_the_panels_pages_are_all_given_one_start(tmp_path, qapp):
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from workflow.viewgam_runner import ViewgamRunner
    names = {}
    for name, points in (("a", PROPHOTO), ("b", PRINTER)):
        names[name] = tmp_path / f"{name}.html"
        names[name].write_text("<html><head></head><Scene><Shape><Coordinate "
                               f"point='{points}'></Coordinate></Shape></Scene></html>",
                               encoding="utf-8")
    run = ViewgamRunner(ArgyllRunner(AppSettings()))
    run._primary_html, run._compare_html = names["a"], names["b"]
    got = []
    run.finished.connect(got.append)
    run._on_done(0, tmp_path, lambda _c: None)
    assert got
    said = {re.search(r"_chromiqReach = .*", p.read_text(encoding="utf-8"))[0]
            for p in (names["a"], names["b"], tmp_path / "custom_combined.x3d.html")}
    assert len(said) == 1 and os.path.exists(got[0].html_path)
