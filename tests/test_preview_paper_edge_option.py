"""Preferences > General: "Show the paper edge in the preview" (promised on
the forum, 2026-12-04). Off by default since 4.3.93 (Basti, 2026-12-05);
off hides the grey hairline that
`TiffPreview._draw_paper_edge` draws at the paper's edge (Knut, 2026-12-03,
point 6). Display only: the chart's TIFF never carries it."""
from __future__ import annotations

import pytest

from .test_preview_paper_edge_visible import _grab, _show


@pytest.fixture
def edge_setting(monkeypatch, tmp_path):
    """Every test here works on a settings store of its OWN (review of 4.3.93, S3):
    every `AppSettings()` built during the test (this file's, Preferences', the
    preview's) opens a fresh ini in tmp_path, so Preferences' save (which writes
    every key) never touches the worker's shared store."""
    import core.settings as cs
    import ui.tiff_preview as TP
    from PyQt6.QtCore import QSettings
    ini = str(tmp_path / "paper-edge-settings.ini")
    monkeypatch.setattr(cs, "QSettings",
                        lambda *_a, **_k: QSettings(ini, QSettings.Format.IniFormat))
    TP._PAPER_EDGE_CHOSEN = None
    yield TP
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


def test_off_by_default(edge_setting):
    from core.settings import DEFAULTS
    assert DEFAULTS["preview_paper_edge"] is False
    assert edge_setting.PREVIEW_PAPER_EDGE_KEY == "preview_paper_edge"


def test_no_stored_value_reads_off_and_a_saved_one_stays(edge_setting):
    """4.3.93 (Basti, 2026-12-05): a 4.3.92 install that never touched the box
    has no stored value (Preferences writes it only when it changes): it reads
    off, through the normal default. A value the person saved stays as set."""
    from core.settings import AppSettings
    TP = edge_setting
    s = AppSettings()
    s._qs.remove(TP.PREVIEW_PAPER_EDGE_KEY)
    TP._PAPER_EDGE_CHOSEN = None
    assert TP.paper_edge_chosen() is False
    for saved in (True, False):
        s.set(TP.PREVIEW_PAPER_EDGE_KEY, saved)
        TP._PAPER_EDGE_CHOSEN = None
        assert TP.paper_edge_chosen() is saved


def test_preferences_open_and_saved_untouched_store_nothing(qapp, edge_setting):
    """Opening Preferences and saving without touching the box writes no value,
    so the default keeps deciding."""
    from core.settings import AppSettings
    from ui.dialogs.settings_dialog import SettingsDialog
    TP = edge_setting
    s = AppSettings()
    s._qs.remove(TP.PREVIEW_PAPER_EDGE_KEY)
    TP._PAPER_EDGE_CHOSEN = None
    dlg = SettingsDialog(s)
    assert not dlg._paper_edge_cb.isChecked()
    dlg._save_and_close()
    assert not s._qs.contains(TP.PREVIEW_PAPER_EDGE_KEY)
    dlg.deleteLater()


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
