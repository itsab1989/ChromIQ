"""The ⓘ of "Suppress unexpected colour warning (-S)" names what the box really turns off
(4.3.57, item 15; since 4.3.129 the wrong strip question has its own box).

It named calibration notices, dark-patch range warnings and strip timing;
-S touches none of them. ArgyllCMS's chartread manual: -S suppresses the
"wrong strip" and "unexpected value" warnings, and in the reading helper
`emit_warnings` gates exactly those.
"""
import re
from pathlib import Path

from ui.tabs.tab_measure import suppress_warnings_help

HELPER = Path(__file__).resolve().parent.parent / "native" / \
    "chartread_helper" / "chromiq_chartread.c"


def test_the_help_names_the_two_warnings_and_nothing_else():
    text = suppress_warnings_help()
    assert "reads extremely far from it" in text        # the unexpected colour
    assert "wrong strip now has its own box" in text
    for wrong in ("calibration has changed", "timing", "dark patches"):
        assert wrong not in text


def test_the_helper_still_gates_only_those_warnings_on_minus_s():
    """If the helper ever gates another message on -S, the help is wrong
    again: the unexpected response of a strip and of one patch, and the
    wrong strip only when --wrong-strip was not given."""
    src = HELPER.read_text(encoding="utf-8", errors="replace")
    uses = re.findall(r"if \(.*emit_warnings != 0", src)
    # (2 since 2026-12-31: the wrong strip's stands in cq_seems_other_strip, next line)
    assert len(uses) == 2, uses
    assert src.count("cq_wrong_strip >= 0 ? cq_wrong_strip : emit_warnings != 0") == 1


def test_both_measure_modes_use_it():
    import inspect
    from ui.tabs import tab_measure
    assert inspect.getsource(tab_measure).count("suppress_warnings_help(),") == 2
