"""Runs iccgamut to compute gamut volume and generate an X3DOM 3D visualization."""
from __future__ import annotations

import json
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Callable

from PyQt6.QtCore import QObject, pyqtSignal

from core.logger import get_logger
from core.i18n import tr

if TYPE_CHECKING:
    from core.argyll_runner import ArgyllRunner

log = get_logger(__name__)

_VOLUME_RE = re.compile(r"Total volume of gamut is ([\d.]+)")


# iccgamut prints only 2 explicit error() calls (both about VRML output write
# failures), but icclib upstream can also print "Error: " prefixed lines when
# the ICC file is unreadable or missing a LUT. Cover both.
_ICCGAMUT_ERROR_PATTERNS: list[tuple[re.Pattern[str], str, str]] = [
    # L835 / L966 — VRML / X3D / DRM file creation/close failures (Argyll typo: "faile")
    (re.compile(r"new_vrml fail(?:e|ed) for file '([^']+)'"),
     "vrml_write",
     "Could not write the gamut visualisation file '{0}'. Check that the "
     "temporary folder is writable."),
    (re.compile(r"Error closing output file '([^']+)'"),
     "vrml_close",
     "Could not finalise the gamut visualisation file '{0}'."),
    # Generic icclib "Error: X" or "ICC profile error" lines that iccgamut
    # forwards. Surface as a structured reason if no more specific pattern
    # matched first.
    (re.compile(r"(?:^|\s)(?:Error|ICC profile error)\s*:\s*(.+)$"),
     "icc_read",
     "iccgamut could not read the ICC profile.\n\nArgyll reported: {0}"),
]

# JS for the X3D <Background> node only. The colour remap that used to
# live here ran at DOMContentLoaded but X3DOM had already parsed the X3D
# nodes via a body-script-triggered init and cached the GPU buffers, so
# late attribute mutations on <color> / <material> did not propagate. The
# remap now runs in Python at patch time (see _apply_chromiq_colors), so
# X3DOM reads the final colours straight from disk. The background needs
# to remain JS-driven because it reads the CSS body background at runtime
# and has to follow live Light/Dark switches.
_THEMED_JS = """\
(function () {
  function applyBackground() {
    var bgStr = window.getComputedStyle(document.body).backgroundColor;
    var m = bgStr.match(/rgba?\\(\\s*(\\d+)\\s*,\\s*(\\d+)\\s*,\\s*(\\d+)/);
    if (!m) return;
    var sky = (+m[1]/255).toFixed(5) + ' '
            + (+m[2]/255).toFixed(5) + ' '
            + (+m[3]/255).toFixed(5);
    var scene = document.querySelector('scene');
    if (!scene) return;
    var bgNode = scene.querySelector('background');
    if (bgNode) {
      bgNode.setAttribute('skyColor', sky);
      bgNode.setAttribute('groundColor', sky);
    } else {
      // X3D Background has TWO hemispheres (sky + ground). Setting only
      // skyColor leaves groundColor at its default (pure black), giving
      // a half-black horizon split. Set both to the same colour for a
      // uniform background that matches the surrounding panel frame.
      bgNode = document.createElement('background');
      bgNode.setAttribute('skyColor', sky);
      bgNode.setAttribute('groundColor', sky);
      scene.insertBefore(bgNode, scene.firstChild);
    }
  }
  document.addEventListener('DOMContentLoaded', applyBackground);
  document.addEventListener('x3dom-initialized', function() { setTimeout(applyBackground, 50); });
})();
"""


#: ArgyllCMS's x3dom (1.6.3) knows nothing of ``devicePixelRatio``: on a Retina
#: display it drew a quarter of the pixels there are, and every 3D view looked
#: soft. Here the canvas gets one pixel for each of the display's, while x3dom
#: goes on being told the size in CSS pixels: the mouse, the picking and the
#: view are worked out as before, only what reaches the screen is drawn finer.
#: No GPU draws a line wider than one pixel, so a line is drawn three times, a
#: pixel apart, to stay as thick as it was.
#: Only at a ratio of exactly 2, the one it was tried on. At any other, and where
#: the graphics card does not give so large a picture, x3dom draws as it always did.
_SHARP_JS = """\
(function () {
  var refused = false;
  function ratio() { return !refused && window.devicePixelRatio === 2 ? 2 : 1; }
  function sharpen(canvas) {
    var own = {}, css = {width: 300, height: 150}, r = ratio(), known = null;
    ['width', 'height'].forEach(function (side) {
      own[side] = Object.getOwnPropertyDescriptor(HTMLCanvasElement.prototype, side);
      Object.defineProperty(canvas, side, {
        get: function () { return css[side]; },
        set: function (v) {
          css[side] = parseInt(v, 10) || 0;
          fill(side);
          if (known && !given(known)) plain();
        }
      });
    });
    function fill(side) { own[side].set.call(canvas, Math.round(css[side] * r)); }
    function draw_at(n) { r = n; fill('width'); fill('height'); }
    function plain() { refused = true; draw_at(1); }
    draw_at(r);
    function given(gl) {              // a card may give less than was asked for
      return r === 1 || (!gl.isContextLost()
                         && gl.drawingBufferWidth >= Math.round(css.width * r)
                         && gl.drawingBufferHeight >= Math.round(css.height * r));
    }
    var put = canvas.setAttribute, get = canvas.getAttribute;
    canvas.setAttribute = function (name, v) {
      if (name in css) canvas[name] = v; else put.call(canvas, name, v);
    };
    canvas.getAttribute = function (name) {
      return name in css ? String(css[name]) : get.call(canvas, name);
    };
    var open = canvas.getContext;
    canvas.getContext = function () {
      var gl = open.apply(canvas, arguments);
      if (r !== 1 && !gl) {           // too large? or not to be had at all
        draw_at(1);
        gl = open.apply(canvas, arguments);
        if (gl) refused = true; else draw_at(ratio());
      } else if (r !== 1 && !given(gl)) plain();
      if (gl && gl !== known) { known = gl; draw_finer(gl); }
      return gl;
    };
    function draw_finer(gl) {
      var area = [0, 0, css.width, css.height], buffer = null;
      var viewport = gl.viewport, bind = gl.bindFramebuffer;
      function aim(dx, dy) {          // x3dom's own buffers keep their size
        var k = buffer ? 1 : r;
        viewport.call(gl, Math.round(area[0] * k) + dx, Math.round(area[1] * k) + dy,
                      Math.round(area[2] * k), Math.round(area[3] * k));
      }
      gl.viewport = function (x, y, w, h) { area = [x, y, w, h]; aim(0, 0); };
      gl.bindFramebuffer = function (target, b) {
        bind.call(gl, target, b);
        buffer = b;
        aim(0, 0);
      };
      ['drawArrays', 'drawElements'].forEach(function (name) {
        var draw = gl[name];
        gl[name] = function (mode) {
          var line = mode === gl.LINES || mode === gl.LINE_STRIP || mode === gl.LINE_LOOP;
          if (!line || buffer || r === 1) return draw.apply(gl, arguments);
          draw.apply(gl, arguments);
          aim(1, 0);
          draw.apply(gl, arguments);
          aim(0, 1);
          draw.apply(gl, arguments);
          aim(0, 0);
        };
      });
    }
    window.addEventListener('resize', function () {   // moved to another display
      if (ratio() === r) return;
      draw_at(ratio());
      if (known && !given(known)) plain();
      if (canvas.parent && canvas.parent.doc) canvas.parent.doc.needRender = true;
    });
    return canvas;
  }
  document.addEventListener('DOMContentLoaded', function () {
    var proto = window.x3dom && x3dom.X3DCanvas && x3dom.X3DCanvas.prototype;
    var make = proto && proto._createHTMLCanvas;
    if (!make) return;                // another x3dom: as it draws by itself
    proto._createHTMLCanvas = function () {
      var create = document.createElement;
      document.createElement = function (tag) {
        var made = create.apply(document, arguments);
        return tag === 'canvas' ? sharpen(made) : made;
      };
      try { return make.apply(this, arguments); }
      finally { document.createElement = create; }
    };
  });
})();
"""


#: Where a gamut's view starts. iccgamut looks from 340 away whatever the size of
#: the gamut: a printer's fits, one like ProPhoto's was cut off (4.3.143). Only
#: then the view starts, and RESET VIEW goes, as far back as it takes to show all
#: of ``_chromiqReach``: [how far from the middle, how far to the front] of the
#: outermost points of every gamut on show, across and up. A view the user has
#: turned, moved or zoomed is left alone. ``_chromiqAway`` is for the panel, which
#: keeps such a view when it changes to another page.
_START_JS = """\
(function () {
  var OWN = 340, AIR = 0.96;
  function away() {                   // from the camera to the middle of Lab
    var reach = window._chromiqReach, w = window.innerWidth, h = window.innerHeight;
    if (!reach || !w || !h) return OWN;
    function need(room) {
      var most = 0, t = Math.tan(Math.PI / 8) * room;
      reach.across.forEach(function (p) { most = Math.max(most, p[1] + p[0] / (t * w / h)); });
      reach.up.forEach(function (p) { most = Math.max(most, p[1] + p[0] / t); });
      return most;
    }
    return need(1) <= OWN ? OWN : need(AIR);
  }
  function same(m) { return m.equals(x3dom.fields.SFMatrix4f.identity()); }
  function scene() {
    var x = document.querySelector('x3d'), eye = document.querySelector('viewpoint');
    var doc = x && x.runtime && x.runtime.canvas && x.runtime.canvas.doc;
    if (!eye || !eye._x3domNode || !doc || !doc._viewarea) return null;
    return {doc: doc, area: doc._viewarea, eye: eye._x3domNode};
  }
  function untouched(s) {
    return same(s.area._rotMat) && same(s.area._transMat)
      && Math.abs(s.eye._viewMatrix._23 + s.eye._vf.position.z) < 0.01;
  }
  function go(s, z) {
    if (s.eye._vf.position.z === z) return;
    s.eye._vf.position.z = z;
    s.eye.resetView();
    s.doc.needRender = true;
  }
  window._chromiqAway = function (z) {
    var s = scene();
    if (z) go(s, z);
    return s && !untouched(s) ? s.eye._vf.position.z : 0;
  };
  document.addEventListener('DOMContentLoaded', function () {
    var eye = document.querySelector('viewpoint'), z = away();
    if (eye && z !== OWN) eye.setAttribute('position', '0 0 ' + z);
    var area = window.x3dom && x3dom.Viewarea && x3dom.Viewarea.prototype;
    if (!area) return;
    var reset = area.resetView;       // the button and x3dom's own key
    area.resetView = function () {
      var s = scene();
      if (s) s.eye._vf.position.z = away();
      return reset.apply(this, arguments);
    };
  });
  window.addEventListener('resize', function () {
    var s = scene();
    if (s && untouched(s)) go(s, away());
  });
})();
"""

_SURFACE_RE = re.compile(r"<Coordinate\b[^>]*?\bpoint\s*=\s*'([^']*)'", re.IGNORECASE)
_START_RE = re.compile(r"<script id='chromiq-start'>.*?</script>\n", re.DOTALL)


def _outermost(points: "set[tuple[float, float]]") -> list[list[float]]:
    """Those of (from the middle, to the front) that can decide the distance:
    no other is as far out and as far in front."""
    kept: list[list[float]] = []
    for out, front in sorted(points, reverse=True):
        if not kept or front > kept[-1][1]:
            kept.append([out, front])
    return kept


def start_uncut(*pages: "Path | str | None") -> None:
    """Let the gamuts on *pages* start uncut, all of them from the same place,
    so that they keep one scale when the view changes from one to the other.
    May be called again, with more pages."""
    try:
        texts = {Path(p): Path(p).read_text(encoding="utf-8") for p in pages if p}
        across, up = set(), set()
        for text in texts.values():
            for found in _SURFACE_RE.findall(text):
                at = [round(float(v), 2) for v in found.replace(",", " ").split()]
                for x, y, z in zip(at[::3], at[1::3], at[2::3]):
                    across.add((abs(x), z))
                    up.add((abs(y), z))
        reach = json.dumps({"across": _outermost(across), "up": _outermost(up)})
        script = (f"<script id='chromiq-start'>\nwindow._chromiqReach = {reach};\n"
                  f"{_START_JS}</script>\n")
        for path, text in texts.items():
            text = _START_RE.sub("", text)
            path.write_text(text.replace("</head>", script + "</head>", 1),
                            encoding="utf-8")
    except (OSError, ValueError):
        log.warning("3D gamut: the view keeps ArgyllCMS's start", exc_info=True)


# ChromIQ accent palette — same six hue bands the JS used to define, ported
# to Python so the remap runs at patch time (before X3DOM parses the file)
# instead of as a DOM mutation that X3DOM ignores after init.
# Tuple: (hue_lo, hue_hi, accent_hue, accent_saturation).
_THEME_ACCENTS = (
    (330, 360, 345, 0.995),
    (  0,  30, 345, 0.995),
    ( 30,  80,  39, 0.990),
    ( 80, 165, 158, 0.600),
    (165, 210, 190, 0.630),
    (210, 330, 254, 1.000),
)

# Cap applied to vertex lightness when remapping. The original JS kept L
# unchanged, so vertices at the gamut's white tip (L≈1.0) rendered pure
# white regardless of the accent hue. Capping keeps the bright top
# visibly tinted with the accent colour instead of blowing out to white.
# Low-L (dark tip) is left untouched — pure black there is fine.
# 0.92 balances: tip is still slightly off-white (visible tint) while
# overall surface brightness reads close to the combined-view
# transparency-lifted appearance for parity between alone and combined.
_L_CAP = 0.92


def _rgb_to_hsl(r: float, g: float, b: float) -> tuple[float, float, float]:
    mx, mn = max(r, g, b), min(r, g, b)
    d = mx - mn
    l = (mx + mn) / 2
    h = 0.0
    s = 0.0
    if d > 0:
        s = d / (2 - mx - mn) if l > 0.5 else d / (mx + mn)
        if mx == r:
            h = ((g - b) / d + (6 if g < b else 0)) / 6
        elif mx == g:
            h = ((b - r) / d + 2) / 6
        else:
            h = ((r - g) / d + 4) / 6
    return h * 360, s, l


def _hue_helper(p: float, q: float, t: float) -> float:
    if t < 0:
        t += 1
    if t > 1:
        t -= 1
    if t < 1 / 6:
        return p + (q - p) * 6 * t
    if t < 0.5:
        return q
    if t < 2 / 3:
        return p + (q - p) * (2 / 3 - t) * 6
    return p


def _hsl_to_rgb(h: float, s: float, l: float) -> tuple[float, float, float]:
    if s == 0:
        return l, l, l
    h_norm = h / 360
    q = l * (1 + s) if l < 0.5 else l + s - l * s
    p = 2 * l - q
    return (
        _hue_helper(p, q, h_norm + 1 / 3),
        _hue_helper(p, q, h_norm),
        _hue_helper(p, q, h_norm - 1 / 3),
    )


def _remap_chromiq_color(rgb_str: str) -> str:
    """Remap a space-separated RGB triplet string to ChromIQ accents.

    Mirrors the JS remapColors() this module used to ship in _THEMED_JS,
    with a max-lightness cap to keep the brightest gamut vertices from
    rendering as pure white.
    """
    parts = rgb_str.split()
    out: list[str] = []
    for i in range(0, len(parts) - 2, 3):
        try:
            r = float(parts[i])
            g = float(parts[i + 1])
            b = float(parts[i + 2])
        except ValueError:
            continue
        h, s, l = _rgb_to_hsl(r, g, b)
        if l > _L_CAP:
            l = _L_CAP
        nh, ns = 0.0, 0.0
        if s >= 0.15:
            for lo, hi, ah, ays in _THEME_ACCENTS:
                if lo <= h < hi:
                    nh, ns = ah, ays
                    break
        nr, ng, nb = _hsl_to_rgb(nh, ns, l)
        out.append(f"{nr:.5f}")
        out.append(f"{ng:.5f}")
        out.append(f"{nb:.5f}")
    return " ".join(out)


# X3D allows both <Color color='r g b r g b ...'> per-vertex arrays and
# <Material diffuseColor='r g b'> per-shape solid colours. iccgamut emits
# both — Color for the gamut surface, Material for axes/labels.
_COLOR_TAG_RE = re.compile(
    r"(<\s*[Cc]olor\b[^>]*?\bcolor\s*=\s*['\"])([^'\"]*)(['\"])",
    re.DOTALL,
)
_MATERIAL_TAG_RE = re.compile(
    r"(<\s*[Mm]aterial\b[^>]*?\b[Dd]iffuse[Cc]olor\s*=\s*['\"])([^'\"]*)(['\"])",
    re.DOTALL,
)


def _apply_chromiq_colors(html_text: str) -> str:
    """Rewrite every X3D Color/Material colour attribute in-place."""
    html_text = _COLOR_TAG_RE.sub(
        lambda m: m.group(1) + _remap_chromiq_color(m.group(2)) + m.group(3),
        html_text,
    )
    html_text = _MATERIAL_TAG_RE.sub(
        lambda m: m.group(1) + _remap_chromiq_color(m.group(2)) + m.group(3),
        html_text,
    )
    return html_text


def _patch_html(html_path: Path, themed: bool = True, bg: str = "#111111") -> None:
    """Inject page background, expand X3D canvas, and optionally apply theme colors."""
    try:
        text = html_path.read_text(encoding="utf-8")
        style = (
            "<style>\n"
            f"  html, body {{ background: {bg}; margin: 0; padding: 0;"
            " overflow: hidden; }\n"
            "  x3d, x3d > canvas, x3d > div {"
            " border: 0 !important; outline: 0 !important;"
            " margin: 0 !important; padding: 0 !important; }\n"
            "  canvas { border: 0 !important; outline: 0 !important; }\n"
            "</style>\n"
        )
        # JS always runs — applyBackground needs to set the X3D scene
        # background in both themed and untinted modes. The colour remap
        # is themed-only and applies in Python below, before write.
        inject = style + "<script>\n" + _THEMED_JS + _SHARP_JS + "</script>\n"
        text = text.replace("</head>", inject + "</head>", 1)
        text = text.replace("height: 70%;", "height: 100vh;", 1)
        text = text.replace("height='70%'", "height='100vh'", 1)
        if themed:
            text = _apply_chromiq_colors(text)
        html_path.write_text(text, encoding="utf-8")
    except OSError:
        pass


_EDGE_LINES_RE = re.compile(
    r"<Shape>\s*<IndexedLineSet\b.*?</IndexedLineSet>\s*</Shape>", re.DOTALL)
_EDGE_COLOR_RE = re.compile(r"<Color\b.*?</Color>", re.DOTALL)
#: Lines as ArgyllCMS writes them carry the surface's own colours, so on the
#: surface they cannot be seen. One dark colour for all of them instead.
_EDGE_LOOK = ("<Shape><Appearance><Material diffuseColor='0 0 0' "
              "emissiveColor='0 0 0'></Material></Appearance>")


def _add_edge_plot(html_path: Path, edge_path: Path) -> None:
    """Put the lines of ``iccgamut -e`` into the page that is shown.

    iccgamut writes them to a page of their own (``<profile>_e.x3d.html``),
    in the same coordinates as the surface's page."""
    try:
        lines = _EDGE_LINES_RE.findall(edge_path.read_text(encoding="utf-8"))
        text = html_path.read_text(encoding="utf-8")
        head, end, tail = text.rpartition("</Scene>")
        if not lines or not end:
            log.warning("iccgamut: no edge lines in %s", edge_path)
            return
        lines = [_EDGE_COLOR_RE.sub("", ln).replace("<Shape>", _EDGE_LOOK, 1)
                 for ln in lines]
        html_path.write_text(head + "\n".join(lines) + "\n" + end + tail,
                             encoding="utf-8")
    except OSError:
        log.warning("iccgamut: edge plot not added", exc_info=True)


_CHROMIQ_BG_RE = re.compile(
    r"(html, body \{ background: )#[0-9A-Fa-f]{3,8}", re.IGNORECASE
)


def repatch_background(html_path: Path, bg: str) -> None:
    """Swap the already-injected page background to ``bg`` (no re-injection).

    Safe to call repeatedly on a previously-patched file; a no-op on files
    where ``_patch_html`` has not run.
    """
    try:
        text = html_path.read_text(encoding="utf-8")
        new_text, n = _CHROMIQ_BG_RE.subn(rf"\g<1>{bg}", text, count=1)
        if n:
            html_path.write_text(new_text, encoding="utf-8")
    except OSError:
        pass


@dataclass
class GamutViewerParams:
    icc_path: Path
    intent: str = "a"       # -i  a=absolute, r=relative, p=perceptual, s=saturation
    pcs: str = "l"          # -p  l=Lab, j=CIECAM02 Jab
    sres: float = 10.0      # -d  surface resolution (10 = iccgamut's own default)
    axes: bool = True       # omit -n when True
    cusps: bool = False     # -k
    edges: bool = False     # -e
    function: str = "f"     # -f  f=forward, b=backward


class GamutViewer(QObject):
    """Wraps iccgamut to produce gamut volume + X3DOM HTML in a temp directory."""

    finished = pyqtSignal(float, str, str)   # (volume_cc, html_path, gam_path)
    error    = pyqtSignal(str)

    def __init__(self, runner: "ArgyllRunner", parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._runner    = runner
        self._log_lines: list[str] = []
        self._work_dir: Path | None = None
        self._matched_errors: list[tuple[str, str]] = []

    def run(
        self,
        params: GamutViewerParams,
        on_line:   Callable[[str], None],
        on_finish: Callable[[int], None],
        themed:    bool = True,
        bg:        str  = "#111111",
    ) -> None:
        if self._runner.is_running:
            self.error.emit(tr("Another process is already running."))
            return

        self._log_lines = []
        self._params    = params
        self._themed    = themed
        self._bg        = bg

        # iccgamut writes output next to the input file — use a temp dir to
        # avoid polluting the profile folder and to get a known output path.
        work_dir = Path(tempfile.mkdtemp(prefix="chromiq_gamut_"))
        self._work_dir = work_dir
        icc_copy = work_dir / params.icc_path.name
        try:
            if params.icc_path.stat().st_size == 0:
                shutil.rmtree(work_dir, ignore_errors=True)
                self.error.emit(f"empty:{params.icc_path}")
                return
            # copyfile, not copy2: macOS system ColorSync profiles carry
            # SIP-protected BSD flags that copystat cannot replicate.
            shutil.copyfile(params.icc_path, icc_copy)
        except OSError as exc:
            shutil.rmtree(work_dir, ignore_errors=True)
            self.error.emit(tr("Cannot copy ICC file: {exc}").format(exc=exc))
            return

        args = self._build_args(params, icc_copy)
        log.info("iccgamut: %s  [cwd=%s]", " ".join(args), work_dir)

        self._matched_errors = []

        def _accumulate(line: str) -> None:
            self._log_lines.append(line)
            self._scan_line(line)
            on_line(line)

        def _done(code: int) -> None:
            self._on_done(code, icc_copy, on_finish)

        self._runner.run("iccgamut", args, work_dir, on_line=_accumulate, on_finish=_done)

    def _scan_line(self, line: str) -> None:
        for pattern, key, fmt in _ICCGAMUT_ERROR_PATTERNS:
            m = pattern.search(line)
            if m:
                self._matched_errors.append((key, tr(fmt).format(*m.groups())))

    def primary_failure(self) -> tuple[str, str] | None:
        return self._matched_errors[0] if self._matched_errors else None

    def _on_done(
        self,
        code: int,
        icc_copy: Path,
        on_finish: Callable[[int], None],
    ) -> None:
        full_log = "\n".join(self._log_lines)
        m = _VOLUME_RE.search(full_log)

        if m:
            volume = float(m.group(1))
            stem   = icc_copy.stem
            html   = icc_copy.parent / f"{stem}.x3d.html"
            gam    = icc_copy.parent / f"{stem}.gam"
            html_path = str(html) if html.exists() else ""
            gam_path  = str(gam)  if gam.exists()  else ""
            if not html_path:
                log.warning("iccgamut: HTML not found at %s", html)
            else:
                if self._params.edges:
                    _add_edge_plot(html, icc_copy.parent / f"{stem}_e.x3d.html")
                _patch_html(html, self._themed, self._bg)
                start_uncut(html)
            log.info("iccgamut: volume=%.1f cc, html=%s, gam=%s", volume, html_path, gam_path)
            self.finished.emit(volume, html_path, gam_path)
        elif code != 0:
            failure = self.primary_failure()
            if failure is not None:
                self.error.emit(f"tool_error:{code}\n{failure[1]}")
            else:
                tool_err = next(
                    (l for l in reversed(self._log_lines)
                     if "Error" in l or "error" in l),
                    "",
                )
                suffix = ("\n" + tr("{tool} reported: {line}").format(
                    tool="iccgamut", line=tool_err)) if tool_err else ""
                self.error.emit(f"tool_error:{code}{suffix}")
        else:
            self.error.emit(tr("Could not parse gamut volume from iccgamut output — try running with -v flag."))


        on_finish(code)

    @staticmethod
    def _build_args(p: GamutViewerParams, icc_path: Path) -> list[str]:
        args: list[str] = ["-v", "-w"]  # verbose (prints volume) + X3DOM HTML
        if p.intent and p.intent != "a":
            args.append(f"-i{p.intent}")
        if p.pcs and p.pcs != "l":
            args.append(f"-p{p.pcs}")
        # Always said: 4 used to be left out as "the default", which is 10.
        args += ["-d", f"{p.sres:.1f}"]
        if not p.axes:
            args.append("-n")
        if p.cusps:
            args.append("-k")
        if p.edges:
            args.append("-e")
        if p.function and p.function != "f":
            args.append(f"-f{p.function}")
        args.append(str(icc_path.name))
        return args
