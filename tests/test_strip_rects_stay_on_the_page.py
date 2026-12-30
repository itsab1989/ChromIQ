"""A chart's strips never reach past its page (Sebastian, 2026-08-13): what is
anchored to a strip would leave the page with it."""
from __future__ import annotations

import pytest

from ui.tiff_preview import TiffPreview


@pytest.fixture(scope="module")
def qapp_for_preview():
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


# ---- 2026-08-13: strip rects must never reach past the page --------------
def test_detected_strip_rects_are_clamped_to_the_page(qapp_for_preview):
    """A chart with no engine geometry has its strips DETECTED from the page
    image, and that detector returned a rect ending at 3516 px on a 3508 px
    page. Everything anchored to a strip inherits it: the scan arrow, the
    measured-patch blanking, and the overlay legend, which is where Sebastian
    saw it. The clamp lives in the one setter every source goes through."""
    from PyQt6.QtCore import QRect
    from PyQt6.QtGui import QPixmap

    pv = TiffPreview()
    pv._pixmap = QPixmap(2480, 3508)
    pv.set_stripe_rects([QRect(300, 450, 90, 3066),      # bottom 3516: past it
                         QRect(400, 450, 90, 2800)])     # bottom 3250: fine
    tops = [r.y() + r.height() for r in pv._stripe_rects]
    assert max(tops) <= 3508, f"a strip still reaches past the page: {tops}"
    assert tops[1] == 3250, "a rect that already fits must not be moved"


def test_clamping_survives_a_missing_page(qapp_for_preview):
    """No page loaded yet is normal during setup — the setter must not raise
    or discard the rects, or a chart would arrive with no strips at all."""
    from PyQt6.QtCore import QRect
    pv = TiffPreview()
    pv._pixmap = None
    pv.set_stripe_rects([QRect(0, 0, 10, 10)])
    assert len(pv._stripe_rects) == 1


def test_rects_that_arrive_before_the_page_are_clamped_too(qapp_for_preview):
    """The page image is built by a deferred timer, so strip rects normally
    arrive BEFORE there is a pixmap to measure against. Clamping only in the
    setter therefore did nothing at all in the real call order — found by
    testing the fix rather than trusting it (2026-08-13)."""
    from PyQt6.QtCore import QRect
    from PyQt6.QtGui import QPixmap

    pv = TiffPreview()
    pv._pixmap = None                       # page not loaded yet
    pv.set_stripe_rects([QRect(300, 450, 90, 4000)])     # bottom 4450
    assert pv._stripe_rects[0].height() == 4000, "nothing to clamp against yet"

    pv._pixmap = QPixmap(2480, 3508)        # …the page arrives
    pv._clamp_stripe_rects_to_page()
    r = pv._stripe_rects[0]
    assert r.y() + r.height() <= 3508, "the rect must be trimmed once the page is known"


def test_the_render_applies_the_clamp():
    """Pin the wiring: the clamp has to run where the pixmap is set, not only
    in the setter, or the deferred case above silently returns."""
    import inspect
    src = inspect.getsource(TiffPreview._update_display)
    assert "_clamp_stripe_rects_to_page" in src
