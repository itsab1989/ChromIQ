"""P8 (Basti's ruling of 2026-12-05): a SpectroScan honeycomb with "Straight
strips" is read one patch at a time. The Measure tab ticks and greys
"Patch-by-patch" for it, as for a CR30 chart; a SpectroScan chart that is not
turned (or saved before the ruling, without `ss_hex_turned`) keeps the
person's own choice, and the next chart gets it back. (Review S3 of
2026-12-05.)"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.test_cr30_registration import _measure_tab, _ti1_with_ti2_sibling
from workflow.layout_engine import presets as P

SS = "SpectroScan"


def _ss_chart(stem: Path, *, turned: bool, marker: bool = True) -> Path:
    stem.parent.mkdir(parents=True, exist_ok=True)
    ti1 = _ti1_with_ti2_sibling(stem, SS)
    rec = P.LayoutRecipe(instrument="SS", paper="A4", hflag=True,
                         hex_flat_top=turned).to_dict()
    if not marker:
        rec.pop(P.SS_TURN_KEY, None)
        rec["hex_flat_top"] = turned
    stem.with_suffix(".channels.json").write_text(
        json.dumps({"layout": {"engine": "chromiq", "recipe": rec}}),
        encoding="utf-8")
    return ti1


def test_a_turned_spectroscan_chart_is_read_patch_by_patch(qapp, tmp_path):
    tab, _ = _measure_tab(tmp_path, "argyll")
    tab._pbp_cb.setChecked(False)
    tab._m_pbp_cb.setChecked(False)
    tab.set_ti1_path(_ss_chart(tmp_path / "t" / "c", turned=True))
    assert tab._chart_is_turned_ss_hex() is True
    assert tab._resolve_patch_by_patch("guided") is True
    assert tab._resolve_patch_by_patch("manual") is True
    for cb in (tab._pbp_cb, tab._m_pbp_cb):
        assert cb.isChecked() and not cb.isEnabled() and not cb.isHidden()
        assert "SpectroScan" in cb.toolTip()


@pytest.mark.parametrize("turned,marker", [(False, True), (True, False)],
                         ids=["standard honeycomb", "saved before the ruling"])
def test_an_unturned_spectroscan_chart_keeps_the_persons_choice(
        qapp, tmp_path, turned, marker):
    tab, _ = _measure_tab(tmp_path, "argyll")
    tab._pbp_cb.setChecked(False)
    tab._m_pbp_cb.setChecked(False)
    tab.set_ti1_path(_ss_chart(tmp_path / "u" / "c", turned=turned, marker=marker))
    assert tab._chart_is_turned_ss_hex() is False
    assert tab._resolve_patch_by_patch("manual") is False
    assert tab._m_pbp_cb.isEnabled()


def test_the_next_chart_gets_the_persons_choice_back(qapp, tmp_path):
    tab, _ = _measure_tab(tmp_path, "argyll")
    tab._pbp_cb.setChecked(False)
    tab._m_pbp_cb.setChecked(False)
    tips = (tab._pbp_cb.toolTip(), tab._m_pbp_cb.toolTip())
    tab.set_ti1_path(_ss_chart(tmp_path / "t" / "c", turned=True))
    assert tab._m_pbp_cb.isChecked()
    tab.set_ti1_path(_ss_chart(tmp_path / "u" / "c", turned=False))
    assert tab._pbp_cb.isChecked() is False and tab._m_pbp_cb.isChecked() is False
    assert tab._pbp_cb.isEnabled() and tab._m_pbp_cb.isEnabled()
    assert (tab._pbp_cb.toolTip(), tab._m_pbp_cb.toolTip()) == tips
