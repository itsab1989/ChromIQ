"""The gamut count box's valueChanged goes to a named bound method, not to a
lambda capturing ``self`` (the crash class of ``ui/fade_scroll.py``, CLAUDE.md;
flagged by the speed audit of 2026-12-05). Behaviour is the same: the slot
refreshes the count line, as the lambda did."""
import inspect


def test_the_spin_is_connected_to_the_named_slot():
    from ui.tabs.tab_chart import TabChart
    src = inspect.getsource(TabChart)
    assert "lambda _v: self._update_gamut_count_line()" not in src
    assert ("self._gamut_count_spin.valueChanged.connect(\n"
            "            self._on_gamut_count_spin_changed)") in src


def test_the_slot_refreshes_the_line():
    from ui.tabs.tab_chart import TabChart
    calls = []

    class Stand:
        def _update_gamut_count_line(self):
            calls.append(1)
    TabChart._on_gamut_count_spin_changed(Stand(), 7)
    assert calls == [1]
