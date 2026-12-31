"""Every x3dom view draws one pixel for each pixel of the display (4.3.143).

ArgyllCMS's x3dom never asks for ``devicePixelRatio``: on a Retina display its
canvas had a quarter of the pixels there are. The page we patch gives the canvas
its pixels and leaves x3dom the size it knows, so a drag turns the plot as far
as it did. The page runs in a process of its own, at a display ratio of 2.
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

_PAGE = r'''
import json, sys
from pathlib import Path
from PyQt6.QtCore import QTimer, QUrl
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QApplication
sys.path.insert(0, sys.argv[1])
page, patch, zooms = Path(sys.argv[2]), sys.argv[3], [1.0, 0.5, 1.0]
__import__("workflow." + patch, fromlist=["_"])._patch_html(page, themed=False)
if sys.argv[4]:                       # a graphics card that refuses
    zooms = [1.0]
    page.write_text(page.read_text(encoding="utf-8").replace(
        "<head>", "<head><script>" + sys.argv[4] + "</script>", 1), encoding="utf-8")
app = QApplication(["x"])
view = QWebEngineView()
view.resize(400, 300)
view.show()
out = []
ASK = """(function(){var x=document.querySelector('x3d');
if(!x||!x.runtime||!x.runtime.canvas||!x.runtime.canvas.gl||!x.runtime.canvas.doc._viewarea)return '';
var k=x.runtime.canvas,v=k.doc._viewarea,c=k.canvas,P=HTMLCanvasElement.prototype;
function own(s){return Object.getOwnPropertyDescriptor(P,s).get.call(c)}
var g=x.runtime.canvas.gl.ctx3d||c.getContext('webgl')||c.getContext('experimental-webgl');
g.bindFramebuffer(g.FRAMEBUFFER,null);k.doc.render(k.gl);
v._rotMat=x3dom.fields.SFMatrix4f.identity();v.onMousePress(100,100,1);v.onDrag(150,120,1);v.onMouseRelease(150,120,0,1);
return JSON.stringify({ratio:devicePixelRatio,css:[c.clientWidth,c.clientHeight],buffer:[own('width'),own('height')],
x3dom:[c.width,c.height,v._width,v._height],drawn:Array.from(g.getParameter(g.VIEWPORT)),turned:Array.from(v._rotMat.toGL()).map(n=>+n.toFixed(4))});})()"""
tries = [0]
def ask():
    view.page().runJavaScript(ASK, heard)
def heard(answer):
    tries[0] += 1
    if not answer and tries[0] < 60:
        QTimer.singleShot(250, ask)
        return
    out.append(json.loads(answer) if answer else None)
    if out[-1] is None or len(out) == len(zooms):
        print("ANSWER", json.dumps(out), flush=True)
        import os; os._exit(0)
    view.setZoomFactor(zooms[len(out)])       # another devicePixelRatio
    QTimer.singleShot(1500, ask)
view.loadFinished.connect(lambda _ok: QTimer.singleShot(500, ask))
view.setUrl(QUrl.fromLocalFile(str(page)))
QTimer.singleShot(60000, app.quit)
app.exec()
'''


def colverify_page(work: Path) -> Path:
    """A real x3dom page of ArgyllCMS's, with its x3dom.js beside it."""
    from tests.argyll_env import argyll_tool
    for name, by in (("ref.ti3", 0), ("m.ti3", 6)):
        rows = "\n".join(f"{i + 1} {20 + 7 * i + by} {-40 + 9 * i} {30 - 8 * i}"
                         for i in range(9))
        (work / name).write_text(
            'CTI3\n\nDESCRIPTOR "x"\nORIGINATOR "x"\nDEVICE_CLASS "OUTPUT"\n'
            'COLOR_REP "RGB_LAB"\n\nNUMBER_OF_FIELDS 4\nBEGIN_DATA_FORMAT\n'
            'SAMPLE_ID LAB_L LAB_A LAB_B\nEND_DATA_FORMAT\n\n'
            f"NUMBER_OF_SETS 9\nBEGIN_DATA\n{rows}\nEND_DATA\n", encoding="utf-8")
    subprocess.run([str(argyll_tool("colverify")), "-W", "ref.ti3", "m.ti3"],
                   cwd=work, check=True, capture_output=True, timeout=300)
    return work / "m.x3d.html"


def software_webgl(ratio: float = 1) -> dict:
    """The environment for a web page without a window and without a GPU
    (Chromium's own software renderer), at this display ratio."""
    if importlib.util.find_spec("PyQt6.QtWebEngineWidgets") is None:
        pytest.skip("PyQt6-WebEngine is not installed")
    return dict(os.environ, QT_QPA_PLATFORM="offscreen",
                QT_SCALE_FACTOR=str(ratio),
                QTWEBENGINE_CHROMIUM_FLAGS="--use-gl=angle --use-angle=swiftshader-webgl"
                                           " --enable-unsafe-swiftshader --disable-gpu-compositing")


def _shown(tmp_path: Path, patch: str, ratio: float = 2, refuse: str = "") -> list:
    """What the real page answers at *ratio*, at half of it, and at *ratio* again."""
    env = software_webgl(ratio)
    work = tmp_path / f"{patch}{ratio}"
    work.mkdir(exist_ok=True)
    done = subprocess.run(
        [sys.executable, "-c", _PAGE, str(ROOT), str(colverify_page(work)), patch, refuse],
        cwd=work, env=env, capture_output=True, text=True,
        encoding="utf-8", timeout=300)
    said = [ln for ln in done.stdout.splitlines() if ln.startswith("ANSWER ")]
    assert said, f"the page did not finish: {done.stderr[-1500:]}"
    answers = json.loads(said[0][7:])
    if answers[0] is None:
        if refuse:
            _shown(tmp_path, patch, ratio)      # skips where nothing is drawn at all
            pytest.fail("an empty view")
        pytest.skip("no WebGL here: x3dom could not draw")
    return answers


@pytest.mark.parametrize("patch", ["gamut_viewer", "viewgam_runner"])
def test_one_pixel_for_each_of_the_display_and_the_same_feel(tmp_path, patch):
    ours = _shown(tmp_path, patch)
    assert [round(a["ratio"], 2) for a in ours] == [2, 1, 2]
    for a in ours:
        want = [round(side * a["ratio"]) for side in a["css"]]
        assert a["buffer"] == want, "the canvas has not the display's pixels"
        assert a["drawn"] == [0, 0, *want], "only a part of the canvas is drawn"
        # x3dom itself is told the size it always was
        assert a["x3dom"] == a["css"] * 2
    # the same drag turns the plot as far as on a display of ratio 1
    plain = _shown(tmp_path, patch, 1)[0]
    assert plain["buffer"] == plain["css"] == ours[0]["css"]
    assert plain["turned"] == ours[0]["turned"] != [
        1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]


def test_every_page_with_an_x3dom_view_is_patched_with_it():
    """A second way to patch a page must not leave the soft picture behind."""
    import re
    for path in (ROOT / "workflow").glob("*.py"):
        text = path.read_text(encoding="utf-8")
        for body in re.findall(r"inject = style \+ [^\n]+", text):
            assert "_SHARP_JS" in body, path.name


@pytest.mark.parametrize("ratio", [1, 1.25, 1.5])
def test_any_other_display_is_drawn_as_always(tmp_path, ratio):
    first = _shown(tmp_path, "gamut_viewer", ratio)[0]
    assert first["ratio"] == pytest.approx(ratio, abs=.01)
    assert first["buffer"] == first["css"] == first["x3dom"][:2]
    assert first["drawn"] == [0, 0, *first["css"]]


_NO_LARGE_CONTEXT = """
(function(){var P=HTMLCanvasElement.prototype,open=P.getContext,wide=Object.getOwnPropertyDescriptor(P,'width').get;
P.getContext=function(){return wide.call(this)>this.width?null:open.apply(this,arguments);};})();"""
_A_SMALLER_ONE = """
(function(){var P=WebGLRenderingContext.prototype,own=Object.getOwnPropertyDescriptor(P,'drawingBufferWidth').get;
Object.defineProperty(P,'drawingBufferWidth',{get:function(){return Math.min(400,own.call(this));}});})();"""


@pytest.mark.parametrize("refuse", [_NO_LARGE_CONTEXT, _A_SMALLER_ONE])
def test_a_card_that_refuses_the_large_picture_gets_the_usual_one(tmp_path, refuse):
    """An empty view was the alternative."""
    seen = _shown(tmp_path, "gamut_viewer", 2, refuse)[0]
    assert seen["ratio"] == 2
    assert seen["buffer"] == seen["css"] == [400, 300]
    assert seen["drawn"] == [0, 0, 400, 300]
