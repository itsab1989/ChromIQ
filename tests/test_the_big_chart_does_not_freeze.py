"""A whole measurement is painted with one look at the chart file, not several per patch (4.3.141).

The window stood still for 5 to 7 s with 9,680 patches (20 pages) and 17 s with 56 pages: every patch read the whole
.ti2 twice and asked for its date eight times, and the search for each patch's colour neighbours took five times as
long as it needs."""
from __future__ import annotations

import os

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.test_perf_measure_arrival_paints_the_overlay_once import (  # noqa: E402,F401
    _picture, _preferences_put_back, _reread_route_only, setup)


def test_the_distances_are_numpys_own_to_the_last_bit():
    from workflow.neighbour_check import _distances
    rng = np.random.default_rng(4)
    for digits in (0, 1, 3, 12):
        b = np.round(rng.uniform((0, -90, -90), (100, 90, 90), (900, 3)), digits)
        a = b[rng.permutation(900)[:300]]
        want = np.linalg.norm(a[:, None, :] - b[None, :, :], axis=2)
        assert _distances(a, b).tobytes() == want.tobytes()
    assert _distances(b[:0], b).shape == (0, 900)


def test_a_whole_measurement_asks_the_chart_file_once(setup, monkeypatch):  # noqa: F811
    tab, _ti3, _s, _show, painted = setup
    import ui.ti2_loader as L
    import workflow.layout_engine.labels as B
    reads, labels = [], []
    r, lb = L.read_target_instrument, B.labels_for_chart
    monkeypatch.setattr(L, "read_target_instrument", lambda p: (reads.append(p), r(p))[1])
    monkeypatch.setattr(B, "labels_for_chart", lambda p: (labels.append(p), lb(p))[1])
    before = _picture(tab)
    n = sum(len(v) for v in tab._preview._patch_overlay.values())
    assert n > 60
    real, seen = tab._on_chart_measured, []

    def counted(*a, **kw):
        reads.clear()
        labels.clear()
        real(*a, **kw)
        seen.append((len(reads), len(labels)))
    monkeypatch.setattr(tab, "_on_chart_measured", counted)
    tab._overlay_painted_key = None
    painted.take()
    assert tab._show_overlay_from_existing_ti3()
    assert painted.take() == 1
    assert _picture(tab) == before
    assert len(seen) == 1 and seen[0][0] <= 2 and seen[0][1] <= 2, (seen, n)
    assert tab._labels_held is None and tab._card_pbp_held is None


def test_the_answers_are_let_go_after_an_error(setup, monkeypatch):  # noqa: F811
    tab, *_ = setup
    monkeypatch.setattr(tab, "_with_expected", lambda _p: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        tab._on_chart_measured({"patches": [{}]}, live=False)
    assert tab._labels_held is None and tab._card_pbp_held is None


def test_each_card_still_says_how_its_measurement_is_read(setup):  # noqa: F811
    tab, *_ = setup
    cb = tab._pbp_cb if tab._current_mode() == "guided" else tab._m_pbp_cb
    for on in (True, False):
        cb.setChecked(on)
        tab._overlay_painted_key = None
        assert tab._show_overlay_from_existing_ti3()
        said = {info["pbp"] for items in tab._preview._patch_info.values() for _b, info in items}
        assert said == {on}
