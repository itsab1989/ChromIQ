"""Preferences > General: "Show the paper edge in the preview" (promised on
the forum, 2026-12-04). On by default; off hides the grey hairline that
`TiffPreview._draw_paper_edge` draws at the paper's edge (Knut, 2026-12-03,
point 6). Display only: the chart's TIFF never carries it."""
from __future__ import annotations

import pytest

from .test_preview_paper_edge_visible import _grab, _show


@pytest.fixture
def edge_setting():
    import ui.tiff_preview as TP
    from core.settings import AppSettings
    s = AppSettings()
    before = s.get(TP.PREVIEW_PAPER_EDGE_KEY, True)
    yield TP
    s.set(TP.PREVIEW_PAPER_EDGE_KEY, before)
    TP._PAPER_EDGE_CHOSEN = None


def _edge_pixels(qapp, tmp_path):
    from ui.tiff_preview import TiffPreview
    prev = _show(qapp, tmp_path, True)
    assert prev._paint_border > 0
    arr, dpr = _grab(prev)
    scale, ox, oy = prev._paint_geom
    mid = int(round((oy + 100 * scale) * dpr))
    near = [tuple(int(c) for c in arr[mid, x])
            for x in range(int((ox - 1) * dpr) - 2, int(ox * dpr))]
    prev.close()
    return TiffPreview.PAPER_EDGE_RGBA[:3] in near


def test_on_by_default(edge_setting):
    from core.settings import DEFAULTS
    assert DEFAULTS["preview_paper_edge"] is True
    assert edge_setting.PREVIEW_PAPER_EDGE_KEY == "preview_paper_edge"


def test_off_hides_the_line_and_on_shows_it(qapp, tmp_path, edge_setting):
    TP = edge_setting
    TP.set_paper_edge_chosen(True)
    assert _edge_pixels(qapp, tmp_path)
    TP.set_paper_edge_chosen(False)
    assert not TP.paper_edge_chosen()
    assert not _edge_pixels(qapp, tmp_path)


def test_nothing_that_writes_a_chart_reads_it():
    """Display only: no chart, TIFF, PostScript or PDF writer reads the
    option; only the preview and Preferences do."""
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    readers = sorted(p.relative_to(root).as_posix()
                     for d in ("workflow", "core", "ui")
                     for p in (root / d).rglob("*.py")
                     if "preview_paper_edge" in p.read_text(encoding="utf-8")
                     or "paper_edge_chosen" in p.read_text(encoding="utf-8"))
    assert readers == ["core/settings.py", "ui/dialogs/settings_dialog.py",
                       "ui/tiff_preview.py"], readers


def test_preferences_switch_it(qapp, edge_setting):
    from core.settings import AppSettings
    from ui.dialogs.settings_dialog import SettingsDialog
    s = AppSettings()
    edge_setting.set_paper_edge_chosen(True)
    dlg = SettingsDialog(s)
    assert dlg._paper_edge_cb.isChecked()
    dlg._paper_edge_cb.setChecked(False)
    dlg._save_and_close()
    assert s.get("preview_paper_edge") is False
    assert edge_setting.paper_edge_chosen() is False
    dlg.deleteLater()
