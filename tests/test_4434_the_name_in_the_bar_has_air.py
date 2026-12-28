# SPDX-License-Identifier: AGPL-3.0-or-later
"""The bar above the preview: the name under the caption keeps clear of the bar's lower
edge (Sebastian, 2026-12-28), and the bar is not higher than before. The heading of
Check & Refine, which copies this bar, keeps the same distances."""
from __future__ import annotations

import pytest

from ui.tiff_preview import TiffPreview


@pytest.fixture
def preview(qtbot):
    v = TiffPreview()
    qtbot.addWidget(v)
    v.resize(600, 500)
    v.set_caption("CHART PREVIEW")
    v.show()
    return v


def test_the_name_has_air_and_the_bar_is_not_higher(preview, tmp_path):
    cap, name = preview._caption_lbl, preview._filename_lbl
    preview._update_filename_label([])
    alone = cap.sizeHint().height()                    # 4 px above and below, as before
    preview._update_filename_label([tmp_path / "Harbour-pjpg-verify_gqy.tif"])
    assert name.text() and not name.isHidden()
    now = cap.sizeHint().height() + name.sizeHint().height()
    air = name.sizeHint().height()
    look = name.styleSheet()
    assert look.count("padding: 0 8px 4px 8px;") == 1
    name.setStyleSheet(look.replace("padding: 0 8px 4px 8px;", "padding: 0 8px 0 8px;"))
    before = name.sizeHint().height()                  # no air under the name, as it was
    assert air - before == 4
    assert now == alone + before


def test_a_caption_alone_is_as_before(preview, tmp_path):
    cap = preview._caption_lbl
    alone = cap.sizeHint().height()
    assert "padding: 4px;" in cap.styleSheet()
    preview._update_filename_label([tmp_path / "chart.tif"])
    assert cap.sizeHint().height() == alone - 4
    preview._update_filename_label([])
    assert cap.sizeHint().height() == alone


def test_a_name_without_a_caption_is_as_before(preview, tmp_path):
    """The 4.3.83 reference charts are compared in such a preview."""
    name = preview._filename_lbl
    preview._update_filename_label([tmp_path / "chart.tif"])
    with_caption = name.sizeHint().height()
    preview.set_caption("")
    assert name.sizeHint().height() == with_caption - 4
    preview.set_caption("CHART PREVIEW")
    assert name.sizeHint().height() == with_caption


def test_the_heading_of_check_and_refine_matches(qapp, qtbot, tmp_path):
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.gamut_panel import GamutPanel
    settings = AppSettings()
    panel = GamutPanel(runner=ArgyllRunner(settings), settings=settings)
    qtbot.addWidget(panel)
    title, names = panel._hdr_lbl, panel._profile_lbl
    panel._icc_path = panel._compare_path = None
    panel._update_profile_header()
    alone = title.sizeHint().height()
    assert "padding: 4px;" in title.styleSheet()
    for mode in (None, "light", "dark", "neutral"):
        if mode:
            panel.set_appearance(mode)
        panel._icc_path = tmp_path / "Harbour-gpyqj.icc"
        panel._update_profile_header()
        assert "padding: 0 8px 4px 8px;" in names.styleSheet(), mode
        assert title.sizeHint().height() == alone - 4, mode
        panel._icc_path = None
        panel._update_profile_header()
        assert title.sizeHint().height() == alone, mode
