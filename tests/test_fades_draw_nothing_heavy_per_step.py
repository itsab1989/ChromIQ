"""The pause note's fade stays smooth (Basti,
2026-10-23: "the fade in and out of the overlay sometimes does not look
smooth").

Measured on screen with the replay instrument (agent20/fade_timing_before):
drawing the pause note took 140 to 170 ms, and its opacity fade repaints it
on every step, so a 110 ms fade got one or two frames 150 ms apart. A repaint of the
page alone cost 11 ms of a 16 ms frame: it was scaled again with smooth
filtering. These tests hold the fixes: the note is drawn once into a picture
and copied, and the page is scaled once per size.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


from PyQt6.QtGui import QColor, QImage, QPixmap  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from ui import see_through  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_the_pause_note_is_painted_once_and_copied(app, monkeypatch):
    from ui.pause_note import PauseNote
    from PyQt6.QtWidgets import QPushButton
    note = PauseNote()
    a, b = QPushButton("Re-read strip J"), QPushButton("Continue with page 2")
    a.setParent(note)
    b.setParent(note)
    note.set_buttons(a, b)
    note.set_content("Page 1 is done", ["Look over the chart.", "Then continue."],
                     "Found:", ["Nothing looks wrong."])
    note.resize(560, note.height_for_width(560))
    calls = []
    real = see_through.paint_halo_text
    monkeypatch.setattr(see_through, "paint_halo_text",
                        lambda *a, **k: (calls.append(1), real(*a, **k)))
    note.prepare()
    first = len(calls)
    assert first > 0
    for _ in range(5):                       # five fade steps
        note.grab()
    assert len(calls) == first, "a fade step drew the text again"
    # new words, or a new width, draw it again (once)
    note.set_content("Page 2 is done", ["Look again."], "Found:", ["-"])
    note.grab()
    assert len(calls) > first


def test_the_note_is_drawn_before_its_fade_starts():
    from pathlib import Path
    src = (Path(__file__).resolve().parent.parent / "ui/tabs/tab_measure.py"
           ).read_text(encoding="utf-8")
    i = src.index("self._page_pause_box.prepare()")
    j = src.index("self._page_pause_fade.run(self._page_pause_effect.opacity(), 1.0)")
    assert i < j


def test_a_repaint_does_not_scale_the_page_again(app, monkeypatch):
    from ui.tiff_preview import TiffPreview
    pv = TiffPreview()
    pv.resize(500, 700)
    img = QImage(1200, 1800, QImage.Format.Format_RGB32)
    img.fill(QColor(200, 120, 40))
    pv._pixmap = QPixmap.fromImage(img)
    pv._scaled_key = None
    n = {"scaled": 0}
    real = QPixmap.scaled

    def counting(self_, *a, **k):
        n["scaled"] += 1
        return real(self_, *a, **k)
    monkeypatch.setattr(QPixmap, "scaled", counting)
    first = pv._scaled_page(400, 600, 2.0)
    for v in (0.9, 0.6, 0.3, 0.0):
        assert pv._scaled_page(400, 600, 2.0) is first
    assert n["scaled"] == 1
    # a different size, or a new page, is scaled afresh
    pv._scaled_page(410, 600, 2.0)
    img.fill(QColor(30, 120, 200))           # a page with other pixels
    pv._pixmap = QPixmap.fromImage(img)
    pv._scaled_page(410, 600, 2.0)
    assert n["scaled"] == 3
