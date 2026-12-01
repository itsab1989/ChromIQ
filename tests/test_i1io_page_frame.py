"""`workflow.layout_engine.page_frame`: the ONE place for the i1iO's frames (the i1iO
redesign, 2026-12-01, decision B3).

Property tests on seeded random input: every map has its inverse, the point map agrees
with what ChromIQ already does (the preview's turn `TiffPreview._turn`, the display
rotation `support.DISPLAY_ROTATION`, the side file's `chart.to_table_mm` and the table's
`scan.sheet_table_mm`), the edge, margin, movement and alignment maps are the point map
seen through edges, and the picture turn is lossless and is the turn Qt makes on screen.
"""
from __future__ import annotations

import random

import pytest

from workflow.layout_engine import page_frame as pf

SEEDS = range(40)
EDGES = ("top", "right", "bottom", "left")


def _rnd(seed):
    return random.Random(1000 + seed)


# ---- points, rects, movements -------------------------------------------------------------

@pytest.mark.parametrize("seed", SEEDS)
def test_point_round_trips(seed):
    r = _rnd(seed)
    w, h = r.uniform(50, 500), r.uniform(50, 500)
    x, y = r.uniform(-20, w + 20), r.uniform(-20, h + 20)
    X, Y = pf.landscape_of_upright(x, y, h)
    assert pf.upright_of_landscape(X, Y, h) == pytest.approx((x, y), abs=1e-9)
    # the landscape sheet is h wide and w high: a point on the upright page lands on it
    if 0 <= x <= w and 0 <= y <= h:
        assert 0 <= X <= h and 0 <= Y <= w


@pytest.mark.parametrize("seed", SEEDS)
def test_the_point_map_is_the_previews_turn(seed):
    """`TiffPreview._turn(…, 90)` is how the preview turns a 4.3.83 chart on screen; the
    landscape sheet must be exactly that picture."""
    from ui.tiff_preview import TiffPreview
    r = _rnd(seed)
    w, h = r.uniform(50, 500), r.uniform(50, 500)
    x, y = r.uniform(0, w), r.uniform(0, h)
    assert pf.landscape_of_upright(x, y, h) == pytest.approx(
        TiffPreview._turn(x, y, w, h, pf.TURN_DEG))
    X, Y = pf.landscape_of_upright(x, y, h)
    assert pf.upright_of_landscape(X, Y, h) == pytest.approx(
        TiffPreview._unturn(X, Y, w, h, pf.TURN_DEG))
    dx, dy = r.uniform(-9, 9), r.uniform(-9, 9)
    assert pf.upright_move_of_landscape(dx, dy) == pytest.approx(
        TiffPreview._unturn_vector(dx, dy, pf.TURN_DEG))


def test_the_turn_is_the_display_rotation():
    from workflow.i1io import support
    assert pf.TURN_DEG == support.DISPLAY_ROTATION == 90


@pytest.mark.parametrize("seed", SEEDS)
def test_the_table_frame_is_the_landscape_sheet(seed):
    """The side file's table_mm (`chart.to_table_mm`) and the table's own reading of a
    page point (`scan.sheet_table_mm`) are the landscape sheet's point."""
    from workflow.i1io.chart import to_table_mm
    from workflow.i1io.table.scan import sheet_table_mm
    r = _rnd(seed)
    w, h = r.choice([(210.0, 297.0), (215.9, 279.4), (297.0, 420.0),
                     (r.uniform(60, 330), r.uniform(60, 480))])
    x, y = round(r.uniform(0, w), 4), round(r.uniform(0, h), 4)
    assert pf.table_of_upright(x, y, h) == to_table_mm(h, (x, y))
    assert pf.table_of_landscape(*pf.landscape_of_upright(x, y, h)) == pytest.approx(
        sheet_table_mm({"paper_mm": [w, h]}, (x, y)), abs=1e-9)


@pytest.mark.parametrize("seed", SEEDS)
def test_rects_follow_the_point_map(seed):
    r = _rnd(seed)
    h = r.uniform(100, 450)
    x0, x1 = sorted(r.uniform(0, 300) for _ in range(2))
    y0, y1 = sorted(r.uniform(0, h) for _ in range(2))
    R = pf.landscape_rect_of_upright((x0, y0, x1, y1), h)
    corners = [pf.landscape_of_upright(x, y, h) for x in (x0, x1) for y in (y0, y1)]
    assert R == pytest.approx((min(c[0] for c in corners), min(c[1] for c in corners),
                               max(c[0] for c in corners), max(c[1] for c in corners)))
    assert R[0] <= R[2] and R[1] <= R[3]
    assert pf.upright_rect_of_landscape(R, h) == pytest.approx((x0, y0, x1, y1))


@pytest.mark.parametrize("seed", SEEDS)
def test_movements_follow_the_point_map(seed):
    r = _rnd(seed)
    h = r.uniform(100, 450)
    x, y = r.uniform(0, 200), r.uniform(0, h)
    dx, dy = r.uniform(-30, 30), r.uniform(-30, 30)
    a = pf.landscape_of_upright(x, y, h)
    b = pf.landscape_of_upright(x + dx, y + dy, h)
    assert pf.landscape_move_of_upright(dx, dy) == pytest.approx((b[0] - a[0],
                                                                  b[1] - a[1]))
    assert pf.upright_move_of_landscape(*pf.landscape_move_of_upright(dx, dy)) == \
        pytest.approx((dx, dy))


def test_no_negative_zero_from_a_movement():
    """A stored "-0.0" would read as a change in a saved recipe."""
    for v in pf.landscape_move_of_upright(0.0, 0.0) + pf.upright_move_of_landscape(0.0, 0.0):
        assert str(v) == "0.0"


# ---- edges, margins, alignments -----------------------------------------------------------

def test_edges_follow_the_point_map():
    w, h = 210.0, 297.0
    on_edge = {"top": (100.0, 0.0), "right": (w, 150.0), "bottom": (100.0, h),
               "left": (0.0, 150.0)}
    for edge, (x, y) in on_edge.items():
        X, Y = pf.landscape_of_upright(x, y, h)
        landscape_edge = {"top": Y == 0, "right": X == h, "bottom": Y == w,
                          "left": X == 0}
        assert [e for e, hit in landscape_edge.items() if hit] == [
            pf.LANDSCAPE_EDGE_OF_UPRIGHT[edge]]
    assert {pf.UPRIGHT_EDGE_OF_LANDSCAPE[pf.LANDSCAPE_EDGE_OF_UPRIGHT[e]]
            for e in EDGES} == set(EDGES)


@pytest.mark.parametrize("seed", SEEDS)
def test_margins_round_trip_and_follow_the_edges(seed):
    r = _rnd(seed)
    m = tuple(round(r.uniform(0, 40), 3) for _ in range(4))
    L = pf.landscape_margins_of_upright(m)
    for e, v in zip(EDGES, m):
        assert dict(zip(EDGES, L))[pf.LANDSCAPE_EDGE_OF_UPRIGHT[e]] == v
    assert pf.upright_margins_of_landscape(L) == m


def test_the_i1io_margins_of_the_design():
    """DESIGN.md 2.2: the 4.3.83 page L16 T12 R15 B21 is the landscape top 16, right 12,
    bottom 15, left 21."""
    assert pf.landscape_margins_of_upright((12, 15, 21, 16)) == (16, 12, 15, 21)


ALIGNMENTS = ("top-left", "top-center", "top-right", "center-left", "center",
              "center-right", "bottom-left", "bottom-center", "bottom-right")


def test_the_alignment_list_is_the_i1ios():
    from workflow.i1io import table_facts
    assert ALIGNMENTS == table_facts.ALIGNMENTS


@pytest.mark.parametrize("key", ALIGNMENTS)
def test_alignments_follow_the_point_map(key):
    """The place a key names on the upright page lands where the turned key names it on
    the landscape sheet."""
    w, h = 210.0, 297.0

    def place(k, ww, hh):
        down, across = ("center", "center") if k == "center" else k.split("-")
        return ({"left": 0.0, "center": ww / 2, "right": ww}[across],
                {"top": 0.0, "center": hh / 2, "bottom": hh}[down])

    turned = pf.landscape_align_of_upright(key)
    assert turned in ALIGNMENTS
    assert pf.landscape_of_upright(*place(key, w, h), h) == pytest.approx(
        place(turned, h, w))
    assert pf.upright_align_of_landscape(turned) == key


def test_the_design_example_alignment_and_unknown_keys():
    assert pf.landscape_align_of_upright("top-left") == "top-right"
    for key in ("", "nonsense", None):
        assert pf.landscape_align_of_upright(key) == key
        assert pf.upright_align_of_landscape(key) == key


def test_letter_alignment_words():
    """4.3.83's "left" is next to the strips (`chart.strip_letters`); on the landscape
    sheet the letters stand on the left, so next to the strips is their right."""
    assert pf.landscape_letter_align_of_upright("left") == "right"
    assert pf.landscape_letter_align_of_upright("right") == "left"
    assert pf.landscape_letter_align_of_upright("center") == "center"
    # a word 4.3.83 did not know (it drew it as "left") is handed on unchanged
    assert pf.landscape_letter_align_of_upright("bogus") == "bogus"
    assert pf.upright_letter_align_of_landscape("bogus") == "bogus"
    for w in ("left", "center", "right"):
        assert pf.upright_letter_align_of_landscape(
            pf.landscape_letter_align_of_upright(w)) == w


# ---- pixels and the picture ---------------------------------------------------------------

@pytest.mark.parametrize("seed", SEEDS)
def test_pixel_maps_round_trip(seed):
    r = _rnd(seed)
    wp, hp = r.randint(5, 4000), r.randint(5, 4000)
    c, row = r.randrange(wp), r.randrange(hp)
    C, R = pf.landscape_px_of_upright_px(c, row, hp)
    assert 0 <= C < hp and 0 <= R < wp
    assert pf.upright_px_of_landscape_px(C, R, hp) == (c, row)
    c0, c1 = sorted(r.sample(range(wp + 1), 2))
    r0, r1 = sorted(r.sample(range(hp + 1), 2))
    box = pf.landscape_px_box_of_upright((c0, r0, c1, r1), hp)
    assert (box[2] - box[0], box[3] - box[1]) == (r1 - r0, c1 - c0)
    assert pf.upright_px_box_of_landscape(box, hp) == (c0, r0, c1, r1)
    assert pf.landscape_px_rect_of_upright((c0, r0, c1, r1), hp) == box


def _random_picture(seed, mode="RGB", size=(37, 53)):
    from PIL import Image
    r = _rnd(seed)
    img = Image.new(mode, size)
    bands = len(img.getbands())
    img.putdata([tuple(r.randrange(256) for _ in range(bands)) if bands > 1
                 else r.randrange(256) for _ in range(size[0] * size[1])])
    return img


@pytest.mark.parametrize("mode", ["RGB", "CMYK", "L"])
@pytest.mark.parametrize("seed", range(5))
def test_the_picture_turn_is_lossless_and_maps_each_pixel(seed, mode):
    import numpy as np
    img = _random_picture(seed, mode)
    turned = pf.turn_picture(img)
    wp, hp = img.size
    assert turned.size == (hp, wp)
    r = _rnd(seed)
    for _ in range(50):
        c, row = r.randrange(wp), r.randrange(hp)
        assert turned.getpixel(pf.landscape_px_of_upright_px(c, row, hp)) == \
            img.getpixel((c, row))
    assert pf.unturn_picture(turned).tobytes() == img.tobytes()
    a = np.asarray(img)
    assert np.array_equal(pf.turn_array(a), np.asarray(turned))
    assert np.array_equal(pf.unturn_array(pf.turn_array(a)), a)


def test_a_16_bit_picture_turns_losslessly():
    import numpy as np
    r = _rnd(7)
    a = np.array([[r.randrange(65536) for _ in range(23)] for _ in range(31)],
                 dtype=np.uint16)
    from PIL import Image
    img = Image.fromarray(a)
    assert np.array_equal(np.asarray(pf.turn_picture(img)), pf.turn_array(a))
    t = pf.turn_array(np.dstack([a, a[::-1], a[:, ::-1]]))
    assert t.shape == (23, 31, 3) and t[0, 30, 0] == a[0, 0]


def test_the_picture_turn_is_the_turn_qt_shows():
    """The preview turns a 4.3.83 chart with `QTransform().rotate(90)` (lossless,
    `TiffPreview._turn_canvas`). The landscape picture is that same picture."""
    from PyQt6.QtGui import QImage, QTransform
    from PyQt6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    img = _random_picture(3, "RGB", (41, 29))
    q = QImage(img.tobytes(), img.width, img.height, img.width * 3,
               QImage.Format.Format_RGB888).copy()
    turned_q = q.transformed(QTransform().rotate(pf.TURN_DEG)).convertToFormat(
        QImage.Format.Format_RGB888)
    turned = pf.turn_picture(img)
    assert (turned_q.width(), turned_q.height()) == turned.size
    for y in range(turned_q.height()):
        for x in range(turned_q.width()):
            c = turned_q.pixelColor(x, y)
            assert (c.red(), c.green(), c.blue()) == turned.getpixel((x, y))


# ---- which frame a chart is in ------------------------------------------------------------

def test_the_frame_keyword(tmp_path):
    head = 'CTI2\n\nDESCRIPTOR "x"\nORIGINATOR "ChromIQ"\n'
    assert pf.frame_of_ti2_text(head) == pf.UPRIGHT
    assert pf.frame_of_ti2_text(head + 'CHROMIQ_I1IO_FRAME "landscape"\n') == pf.LANDSCAPE
    assert pf.frame_of_ti2_text(head + 'CHROMIQ_I1IO_FRAME "upright"\n') == pf.UPRIGHT
    ti2 = tmp_path / "c.ti2"
    ti2.write_text(head + 'CHROMIQ_I1IO_FRAME "landscape"\nBEGIN_DATA_FORMAT\n'
                   'CHROMIQ_I1IO_FRAME "upright"\n', encoding="utf-8")
    assert pf.chart_frame(ti2) == pf.LANDSCAPE
    assert pf.chart_frame(tmp_path / "missing.ti2") == pf.UPRIGHT
    assert pf.chart_frame(None) == pf.UPRIGHT


def test_page_frame_imports_no_qt():
    import subprocess
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    code = ("import sys; import workflow.layout_engine.page_frame; "
            "print(any(m.startswith('PyQt6') for m in sys.modules))")
    out = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True,
                         text=True, encoding="utf-8", timeout=120)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "False"
