"""A Beta's words on the help cards are shown only while its switch is on.

`docs/adding_an_instrument.md` §9: a Beta switch that is off changes nothing,
in every list, window and file. The review of the help cards (2026-12-02, S1)
found the Beta notes shown to every user; the coordinator's ruling: each note
shows only while its switch is on, exactly like the folder guide's Beta rows.

So, for each Beta the cards know, with it OFF and every other Beta ON, no word
of its own may be anywhere in the cards (steps, notes, the glossary, Overview
of Main Actions, Getting started); with it ON its notes are there. And with
every Beta off, no Beta note is shown at all.
"""
from __future__ import annotations

import os
import re

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

from ui import help_beta_notes as hb  # noqa: E402

#: words only that Beta's notes use (checked in English)
_OWN_WORDS = {
    "dual": ("dual scan",),
    "i1io": ("i1iO table (Beta)", "X-Rite i1iO table reads", ".i1io.json",
             "“i1io-table”", "i1iO 2 + i1Pro 2", "Re-reading on the X-Rite"),
    "isis": ("i1iSis",),
    "barbieri": ("Barbieri", "Spectro32"),
    "fd9": ("FD-9",),
    "bw_mode": ("black and white mode",),
}
#: every switch a test turns: "bw_mode" has notes here and none at measuring
_ALL = hb.BETAS + ("bw_mode",)
#: the notes that belong to each Beta (their headings)
_OWN_NOTES = {
    "dual": (hb.dual_scan_note, hb.dual_reread_note),
    "i1io": (hb.table_note, hb.table_reread_note),
    "isis": (hb.isis_note,),
    "barbieri": (hb.barbieri_note,),
    "fd9": (hb.fd9_note,),
    "bw_mode": (hb.bw_mode_note,),
}


@pytest.fixture
def switch():
    """switch(on={names}) sets the six switches the way the app reads them,
    and puts everything back afterwards."""
    from core.settings import AppSettings
    from workflow.barbieri import support as barbieri
    from workflow.bw_mode import support as bw_mode
    from workflow.fd9 import support as fd9
    from workflow.i1io import support as table
    from workflow.isis import support as isis
    mods = {"i1io": table, "isis": isis, "barbieri": barbieri, "fd9": fd9,
            "bw_mode": bw_mode}
    s = AppSettings()

    def set_(on):
        s.set("i1pro3_conditions_beta", "conditions" in on or "dual" in on)
        s.set("i1pro2_dual_scan", "m1_m2" if "dual" in on else "off")
        for name, mod in mods.items():
            mod.set_enabled_for_this_process(name in on)
    yield set_
    s.unset("i1pro3_conditions_beta")
    s.unset("i1pro2_dual_scan")
    for mod in mods.values():
        mod.set_enabled_for_this_process(None)


def _all_card_text() -> str:
    """Every text the help window shows or prints, as it would be read now."""
    from ui import getting_started as G
    from ui.dialogs import welcome_dialog as W
    from ui.main_actions import main_actions_html
    out = []
    for wf in W.WORKFLOWS:
        for step in wf["steps"]:
            out.append(str(step[1]))
            if len(step) > 3:
                for h, b in step[3]:
                    out += [h, b]
    out += [f"{t}: {d}" for t, d in W.GLOSSARY]
    out.append(re.sub(r"<[^>]+>", " ", main_actions_html()))
    for rows in (G._areas(), G._steps(), G._alternatives()):
        out += [" | ".join(r) for r in rows]
    return "\n".join(out)


def _shown_headings() -> "set[str]":
    from ui.dialogs import welcome_dialog as W
    return {h for wf in W.WORKFLOWS for step in wf["steps"]
            if len(step) > 3 for h, _b in step[3]}


def test_with_every_beta_off_no_beta_note_is_shown(switch):
    switch(on=set())
    for name in _ALL:
        assert not hb.beta_on(name), name
    for fn in (hb.dual_scan_note, hb.conditions_note, hb.table_note,
               hb.isis_note, hb.barbieri_note, hb.fd9_note,
               hb.beta_chart_note, hb.pointer_note,
               hb.calibration_pointer_note, hb.table_reread_note,
               hb.dual_reread_note, hb.bw_mode_note):
        assert fn() is None, fn.__name__
    text = _all_card_text()
    assert "(Beta)" not in text and "(Betas)" not in text
    assert "Betas you switched on" not in text
    for words in _OWN_WORDS.values():
        for w in words:
            assert w not in text, w
    assert hb.main_action_routes() == []
    assert hb.bw_mode_action_rows() == []
    assert hb.import_glossary_tail() == ""
    assert hb.getting_started_measure_tail() == ""


@pytest.mark.parametrize("beta", _ALL)
def test_a_beta_that_is_off_is_not_named_while_the_others_are_on(switch,
                                                                  beta):
    others = set(_ALL) - {beta}
    switch(on=others)
    assert not hb.beta_on(beta)
    text = _all_card_text()
    for w in _OWN_WORDS[beta]:
        assert w not in text, f"{beta} is off, and the cards say {w!r}"
    for fn in _OWN_NOTES[beta]:
        assert fn() is None


@pytest.mark.parametrize("beta", _ALL)
def test_a_beta_that_is_on_has_its_notes(switch, beta):
    switch(on={beta})
    assert hb.beta_on(beta)
    heads = _shown_headings()
    for fn in _OWN_NOTES[beta]:
        note = fn()
        assert note is not None
        assert note[0] in heads, f"{beta}: {note[0]!r} is not on any card"
    text = _all_card_text()
    assert any(w in text for w in _OWN_WORDS[beta]), beta


def test_the_live_notes_follow_a_switch_without_rebuilding_the_cards(switch):
    """The cards are built once, at import; the notes are asked each time
    they are read, so switching a Beta changes what the same step shows."""
    from ui.dialogs import welcome_dialog as W
    step = next(s for wf in W.WORKFLOWS if wf["key"] == "measure_existing"
                for s in wf["steps"] if "Click “Start Measurement”" in s[1])
    switch(on=set())
    off = len(step[3])
    switch(on=set(hb.BETAS) | {"dual"})
    assert len(step[3]) == off + 6
    switch(on=set())
    assert len(step[3]) == off


def test_the_printed_card_follows_the_switch_too(switch):
    """`ui.help_card_print` prints a card's notes; a Beta that is off is not
    on paper either."""
    from ui.dialogs import welcome_dialog as W
    from ui.help_card_print import card_html
    wf = next(w for w in W.WORKFLOWS if w["key"] == "measure_existing")
    switch(on=set())
    assert "X-Rite i1iO table (Beta)" not in card_html(wf)
    switch(on={"i1io"})
    assert "X-Rite i1iO table (Beta)" in card_html(wf)


def test_the_folder_guide_hides_the_colprof_comparison_when_it_is_off(
        monkeypatch):
    """N4: "Also build a colprof profile for comparison" off = no file."""
    import ui.file_guide as fg
    vals = {"profile_engine_beta": True,
            "profile_engine_colprof_comparison": False}
    monkeypatch.setattr(fg, "_setting_on",
                        lambda key, default=False: vals.get(key, default))
    for mod in ("i1io", "isis", "barbieri", "fd9"):
        monkeypatch.setattr(f"workflow.{mod}.support.{mod}_enabled",
                            lambda: False)
    names = [r[0] for r in fg._instrument_beta_rows()]
    assert "colprof-comparison.icc" not in names
    vals["profile_engine_colprof_comparison"] = True
    names = [r[0] for r in fg._instrument_beta_rows()]
    assert "colprof-comparison.icc" in names


@pytest.mark.parametrize("on", [{"conditions"}, {"dual"}, set()])
def test_the_note_on_the_conditions_files_follows_its_two_settings(switch, on):
    """No Betas any more (4.3.138), so not in `BETAS`: the note is there while an i1Pro 3 or an
    i1Pro 2 saves all three."""
    switch(on=on)
    assert (hb.conditions_note() is not None) is bool(on)
    text = _all_card_text()
    for w in ("“conditions”", "-M1.ti3"):
        assert (w in text) is bool(on)
    assert "Betas you switched on" not in text


def test_every_label_a_beta_note_names_is_translated():
    """4.3.137 dropped "Preferences > Beta" from the 13 catalogues, and every
    Beta note named the page in English."""
    import json
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    src = (root / "ui" / "help_beta_notes.py").read_text(encoding="utf-8")
    labels = set(re.findall(r'_(?:ui|label)\(\s*"([^"]+)"\s*\)', src))
    labels.add("Preferences > Beta")
    assert len(labels) > 10
    for f in sorted((root / "data" / "i18n").glob("*.json")):
        cat = json.loads(f.read_text(encoding="utf-8"))
        if "@language_name" in cat:
            assert not sorted(k for k in labels if k not in cat), f.name
