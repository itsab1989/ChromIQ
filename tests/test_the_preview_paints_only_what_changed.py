"""The chart preview does no work twice (4.3.141), and never shows an old picture for it.

A new page picture of the same size laid out the whole window and painted all of it a second time; a strip under the
pointer painted the sheet twice; every step of a resize did; and every step of the pointer read the chart's side file.
The picture on screen is compared with a plain QLabel's, which is what the preview used."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PIL import Image, ImageDraw                              # noqa: E402
from PyQt6.QtCore import QEvent, QObject, QPointF, QRect, Qt  # noqa: E402
from PyQt6.QtGui import QColor, QImage, QMouseEvent, QPainter, QPixmap          # noqa: E402
from PyQt6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget  # noqa: E402

from ui.page_label import PageLabel                           # noqa: E402

STYLE = "QLabel { background: #111111; border: 1px solid #333; border-left: none; color: #606060; }"


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


class _Events(QObject):
    def __init__(self, *kinds):
        super().__init__()
        self.kinds, self.n = kinds, 0

    def eventFilter(self, _o, e):
        self.n += e.type() in self.kinds
        return False


def _pump(app):
    for _ in range(6):
        app.processEvents()
        app.sendPostedEvents()


def _pm(w, h, colour, dpr=1.0):
    pm = QPixmap(w, h)
    pm.fill(QColor(colour))
    q = QPainter(pm)                                # fine lines: a picture half a point beside its place shows
    for x in range(0, w, 7):
        q.fillRect(x, 0, 1, h, QColor("black"))
    for y in range(0, h, 9):
        q.fillRect(0, y, w, 1, QColor("white"))
    q.end()
    pm.setDevicePixelRatio(dpr)
    return pm


def _shot(widget):
    return widget.grab().toImage().convertToFormat(QImage.Format.Format_RGB32)


def _like_a_label(label: PageLabel, margins=None, pm=None):
    """What a plain QLabel in the same place shows for the same picture."""
    q = QLabel()
    q.setStyleSheet(label.styleSheet())
    q.setAlignment(label.alignment())
    q.setMinimumSize(label.minimumSize())
    q.resize(label.size())
    q.ensurePolished()
    if margins:
        q.setContentsMargins(*margins)
    q.setEnabled(label.isEnabled())
    pm = pm or label.pixmap()
    if pm.isNull():
        q.setText(label.text())
        q.setFont(label.font())
    else:
        q.setPixmap(pm)
    return _shot(q)


# ---- the label ---------------------------------------------------------------

@pytest.fixture
def label(qapp):
    host = QWidget()
    lay = QVBoxLayout(host)
    lab = PageLabel("No preview")
    lab.setStyleSheet(STYLE)
    lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lab.setMinimumSize(100, 100)
    lay.addWidget(lab)
    host.resize(330, 270)
    host.show()
    _pump(qapp)
    yield lab
    host.close()


def test_a_picture_of_the_same_size_lays_nothing_out(label, qapp):
    label.setPixmap(_pm(200, 150, "red"))
    _pump(qapp)
    ev = _Events(QEvent.Type.LayoutRequest)
    qapp.installEventFilter(ev)
    try:
        label.setPixmap(_pm(200, 150, "blue"))
        _pump(qapp)
        assert ev.n == 0
        label.setPixmap(_pm(210, 150, "blue"))      # another size does
        _pump(qapp)
        assert ev.n > 0
    finally:
        qapp.removeEventFilter(ev)


def test_every_change_shows_what_a_label_shows(label, qapp):
    clear = _pm(200, 150, "red")
    clear.fill(QColor(0, 0, 255, 90))
    steps = [_pm(200, 150, "red"), _pm(200, 150, "blue"), _pm(200, 150, "green"), _pm(211, 150, "blue"),
             _pm(211, 150, "yellow"), _pm(400, 300, "red", 2.0), _pm(400, 300, "blue", 2.0), _pm(400, 300, "blue"),
             _pm(401, 303, "red", 2.0), _pm(401, 303, "blue", 2.0), _pm(301, 203, "red", 1.5),
             _pm(301, 203, "blue", 1.5), _pm(201, 151, "red"), _pm(201, 151, "blue"), _pm(200, 150, "red"), clear, _pm(200, 150, "white"), _pm(600, 700, "red"), _pm(600, 700, "blue")]
    for pm in steps:
        label.setPixmap(pm)
        if pm.devicePixelRatio() == 1.0:            # (QLabel answers with its own copy of any other)
            assert label.pixmap().toImage() == pm.toImage()
        assert _shot(label) == _like_a_label(label, pm=pm)
    label.setContentsMargins(20, 5, 1, 30)
    assert _shot(label) == _like_a_label(label, (20, 5, 1, 30))


ON_A_200_PERCENT_SCREEN = """
import numpy as np
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import QApplication, QLabel
from ui.page_label import PageLabel
app = QApplication([])
app.setStyle("Fusion")
rng = np.random.default_rng(1)

def noise(w, h):
    a = rng.integers(0, 255, (h, w, 4), dtype=np.uint8).tobytes()
    pm = QPixmap.fromImage(QImage(a, w, h, w * 4, QImage.Format.Format_RGB32).copy())
    pm.setDevicePixelRatio(2.0)
    return pm

def made(cls, w, h):
    lab = cls()
    lab.setStyleSheet("QLabel { background: #111; border: 1px solid #333; border-left: none; }")
    lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lab.resize(w, h)
    return lab

for w in (400, 401, 402, 403, 660, 701):
    for h in (300, 301, 303, 540, 601):
        for room in (330, 331):
            mine, plain, pm = made(PageLabel, room, 270), made(QLabel, room, 270), noise(w, h)
            assert mine.devicePixelRatioF() == 2.0
            mine.setPixmap(noise(w, h))
            mine.setPixmap(pm)
            assert mine._page is not None
            plain.setPixmap(pm)
            assert mine.grab().toImage() == plain.grab().toImage(), (w, h, room)
print("SAME")
"""


def test_the_same_pixels_on_a_200_percent_screen():
    """An odd number of screen pixels: QLabel stretches the picture by one, and so does this one."""
    root = Path(__file__).resolve().parent.parent
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_SCALE_FACTOR="2", PYTHONPATH=str(root))
    try:
        r = subprocess.run([sys.executable, "-c", ON_A_200_PERCENT_SCREEN], cwd=root, env=env, timeout=300,
                           capture_output=True, text=True, encoding="utf-8")
    except subprocess.TimeoutExpired:
        pytest.fail("the comparison did not finish in 300 s")
    assert r.returncode == 0 and "SAME" in r.stdout, r.stderr[-2000:]


def test_another_screen_scale_gives_the_picture_back(label, qapp):
    label.setPixmap(_pm(200, 150, "red"))
    label.setPixmap(_pm(200, 150, "blue"))
    assert label._page is not None
    QApplication.sendEvent(label, QEvent(QEvent.Type.DevicePixelRatioChange))
    assert label._page is None
    assert label.pixmap().toImage() == _pm(200, 150, "blue").toImage()


def test_a_text_an_empty_label_and_a_disabled_one(label, qapp):
    label.setPixmap(_pm(200, 150, "red"))
    label.setPixmap(_pm(200, 150, "blue"))
    label.setEnabled(False)
    assert label.pixmap().toImage() == _pm(200, 150, "blue").toImage()
    assert _shot(label) == _like_a_label(label)
    label.setPixmap(_pm(200, 150, "green"))         # while it is disabled
    assert _shot(label) == _like_a_label(label)
    label.setEnabled(True)
    label.setPixmap(_pm(200, 150, "yellow"))
    assert _shot(label) == _like_a_label(label)
    label.setText("Preview error")
    assert label.pixmap().isNull() and label.text() == "Preview error"
    assert _shot(label) == _like_a_label(label)
    label.setPixmap(_pm(200, 150, "red"))
    label.setPixmap(_pm(200, 150, "blue"))
    label.clear()
    assert label.pixmap().isNull()
    assert _shot(label) == _like_a_label(label)


# ---- the preview -------------------------------------------------------------

def _pages(folder):
    out = []
    for n, tint in enumerate(((210, 40, 40), (40, 60, 210))):
        im = Image.new("RGB", (400, 560), "white")
        dr = ImageDraw.Draw(im)
        for i in range(8):
            for j in range(10):
                dr.rectangle((40 + 40 * i, 60 + 45 * j, 79 + 40 * i, 104 + 45 * j),
                             fill=tuple((c + 23 * i + 11 * j) % 256 for c in tint))
        out.append(folder / f"Sheet_{n + 1:02d}.tif")
        im.save(out[-1], dpi=(50, 50))
    return out


STRIPS = [QRect(40 + 40 * i, 60, 40, 450) for i in range(8)]


@pytest.fixture
def view(qapp, tmp_path):
    from ui.tiff_preview import TiffPreview
    p = TiffPreview()
    p.resize(700, 620)
    p.load_tiff(_pages(tmp_path))
    p.set_stripe_rects(STRIPS)
    p.set_page_patch_boxes({n: [QRect(40 + 40 * i, 60 + 45 * j, 40, 45) for i in range(8) for j in range(10)]
                            for n in (0, 1)})
    p.show()
    _pump(qapp)
    p._refresh_timer.stop()
    p._update_display()
    yield p
    p.close()


def _count(p, monkeypatch):
    done = []
    real = p._repaint_label
    monkeypatch.setattr(p, "_repaint_label", lambda: (done.append(1), real())[1])
    return done


def _point(p, x, y):
    s, ox, oy = p._paint_geom
    at = QPointF(p._img_label.mapTo(p, p._virtual_to_label(QPointF(x * s + ox, y * s + oy)).toPoint()))
    QApplication.sendEvent(p, QMouseEvent(QEvent.Type.MouseMove, at, p.mapToGlobal(at), Qt.MouseButton.NoButton,
                                          Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))


def _as_painted_afresh(p):
    """The screen; it is the same after everything kept was thrown away and the page was drawn anew."""
    now = _shot(p._img_label)
    QLabel.setPixmap(p._img_label, p._img_label.pixmap())       # QLabel's own way with the same picture
    p._img_label._page = None
    assert _shot(p._img_label) == now
    p._scaled_key = None
    p._img_label.setText("")                        # (nothing of the old picture is left)
    p._update_display()
    assert _shot(p._img_label) == now
    return now


@pytest.mark.parametrize("turn", (0, 90))
def test_a_strip_under_the_pointer_paints_the_sheet_once(view, monkeypatch, turn):
    p = view
    p.set_view_rotation(turn)
    p.strip_pointed.connect(p.outline_strip)        # as the Measure tab does
    p.set_strip_link(True)
    p.set_stripe_click_enabled(True, {2: True})
    p._refresh_timer.stop()
    done = _count(p, monkeypatch)
    before = _as_painted_afresh(p)
    done.clear()
    _point(p, 140, 200)
    assert (p._hover_stripe, p._outlined_strip, len(done)) == (2, 2, 1)
    _point(p, 142, 300)                             # the same strip: nothing
    assert len(done) == 1
    assert _as_painted_afresh(p) != before
    done.clear()
    QApplication.sendEvent(p, QEvent(QEvent.Type.Leave))
    assert (p._hover_stripe, p._outlined_strip, len(done)) == (-1, -1, 1)
    assert _as_painted_afresh(p) == before


def test_the_outline_alone_is_still_painted_at_once(view, monkeypatch):
    done = _count(view, monkeypatch)
    view.outline_strip(3)                           # from the bars, no pointer on the sheet
    view.outline_strip(-1)
    assert len(done) == 2


def test_an_error_in_a_listener_does_not_hold_the_next_repaint(view, monkeypatch):
    done = _count(view, monkeypatch)
    view._strip_link = True
    with monkeypatch.context() as mp:
        mp.setattr(view, "_strip_under", lambda _pos: 1 / 0)
        with pytest.raises(ZeroDivisionError):
            view.mouseMoveEvent(QMouseEvent(QEvent.Type.MouseMove, QPointF(9, 9), QPointF(9, 9),
                                            Qt.MouseButton.NoButton, Qt.MouseButton.NoButton,
                                            Qt.KeyboardModifier.NoModifier))
    view.outline_strip(4)
    assert len(done) == 1


def test_the_pointer_reads_no_file_where_there_is_no_ink_row(view, monkeypatch):
    import ui.tiff_preview as T
    asked = []
    monkeypatch.setattr(T, "_find_sidecar_channels", lambda path: asked.append(path))
    for x in range(60, 300, 10):
        _point(view, x, 200)
    assert not asked and not view._ink_row.isVisible()


def test_a_step_of_a_resize_paints_the_sheet_once(view, qapp, monkeypatch):
    p = view
    done, told = _count(p, monkeypatch), []
    p.page_painted.connect(lambda: told.append(p._img_label.geometry().getRect()))
    for size in ((680, 600), (720, 640), (500, 640), (700, 620)):
        done.clear()
        told.clear()
        p.resize(*size)
        assert len(done) == 1, size
        assert told[-1] == p._img_label.geometry().getRect()
        _as_painted_afresh(p)
        _pump(qapp)


def test_a_change_before_a_resize_is_not_lost(view):
    p = view
    p.set_overlay_mode("measured")
    p.set_patch_overlay(0, [(QRect(40, 60, 40, 45), QColor("#ff0000"), QColor("#00ff00"), False)])
    p._refresh_timer.stop()
    p.resize(690, 610)
    _as_painted_afresh(p)


def test_no_kept_picture_outlives_what_it_shows(view, qapp):
    p = view
    seen = [_as_painted_afresh(p)]

    def step(act):
        act()
        p._refresh_timer.stop()
        p._update_display()
        _pump(qapp)
        seen.append(_as_painted_afresh(p))
        assert seen[-1] != seen[-2]
    step(lambda: p.show_page(1))
    step(lambda: p.show_page(0))
    assert seen[-1] == seen[0]
    step(lambda: p.set_patch_overlay(0, [(QRect(40, 60, 40, 45), QColor("#ff0000"), QColor("#00ff00"), True)]))
    step(lambda: p.set_overlay_mode("measured"))
    step(lambda: p.set_view_rotation(90))
    step(lambda: p.set_appearance("light"))
    step(lambda: p.set_appearance("neutral"))
    step(lambda: p.set_view_rotation(0))
    step(lambda: p.set_interactive(True))
    step(lambda: p._apply_zoom(2.0))
    step(lambda: p._apply_zoom(1.5))


def test_the_same_file_written_again_shows_its_new_page(view, qapp, tmp_path):
    p = view
    old = _as_painted_afresh(p)
    with Image.open(tmp_path / "Sheet_01.tif") as was:
        im = was.convert("RGB")
    ImageDraw.Draw(im).rectangle((100, 100, 300, 300), fill="black")
    im.save(tmp_path / "Sheet_01.tif", dpi=(50, 50))
    p.load_tiff([tmp_path / "Sheet_01.tif", tmp_path / "Sheet_02.tif"])
    _pump(qapp)
    assert _as_painted_afresh(p) != old
