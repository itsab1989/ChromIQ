"""Empirical per-sheet patch capacity database.

Values measured with Argyll 3.5.0 using:
    printtarg -i<instr> -p<paper> -t300 [-a<scale>] -m<margin> -M<margin> [-L] <file>

The tables cover the lookup baseline (-a 1.0, -m6/-M6, -L) plus expansions for
-m10 and -a 0.95 (i1 / p3 only). Other layout parameter values fall back to a
live binary search.

Key: (instrument_code, double_density, paper_size)
  instrument codes:
    "i1"  = i1Pro / i1Pro 2 / i1Pro 3
    "p3"  = i1Pro 3 Plus (measured with -i3p; much larger patches than i1 — ~5× fewer per sheet)
    "CM"  = ColorMunki / i1Studio / ColorChecker Studio
    "SS"  = SpectroScan (flatbed XY scanner)
  double_density: -h flag — for CM means double density (rig), for SS means hexagon patches
  paper_size: A2, 594x420, 329x483, 483x329, A3, 420x297, 11x17, Legal,
              A4, A4R, Letter, LetterR, 203x254, 127x178, 4x6
"""
from __future__ import annotations

import re

_PER_SHEET_CAPACITY: dict[tuple[str, bool, str], int] = {
    # ---- i1Pro / i1Pro 2 / i1Pro 3 --------------------------------
    ("i1", False, "A2"):       1050,
    ("i1", False, "594x420"):     1512,
    ("i1", False, "329x483"):   819,
    ("i1", False, "483x329"):  1218,
    ("i1", False, "A3"):        735,
    ("i1", False, "420x297"):  1050,
    ("i1", False, "11x17"):     672,
    ("i1", False, "Legal"):     504,
    ("i1", False, "A4"):        504,
    ("i1", False, "A4R"):       560,
    ("i1", False, "Letter"):    504,
    ("i1", False, "LetterR"):   512,
    ("i1", False, "203x254"):   460,
    ("i1", False, "127x178"):   169,
    ("i1", False, "4x6"):       100,
    ("i1", False, "10x15cm"):   100,
    ("i1", False, "postcard"):  100,
    # ---- i1Pro 3 Plus (measured with -i3p; ~5× fewer per sheet than i1) --------
    ("p3", False, "A2"):        225,
    ("p3", False, "594x420"):      324,
    ("p3", False, "329x483"):   171,
    ("p3", False, "483x329"):   261,
    ("p3", False, "A3"):        153,
    ("p3", False, "420x297"):   225,
    ("p3", False, "11x17"):     144,
    ("p3", False, "Legal"):     108,
    ("p3", False, "A4"):        108,
    ("p3", False, "A4R"):       119,
    ("p3", False, "Letter"):    108,
    ("p3", False, "LetterR"):   112,
    ("p3", False, "203x254"):    99,
    ("p3", False, "127x178"):    30,
    ("p3", False, "4x6"):        20,
    ("p3", False, "10x15cm"):    20,
    ("p3", False, "postcard"):   20,
    # ---- ColorMunki / i1Studio / ColorChecker Studio — standard ----
    ("CM", False, "A2"):        490,
    ("CM", False, "594x420"):      480,
    ("CM", False, "329x483"):   308,
    ("CM", False, "483x329"):   288,
    ("CM", False, "A3"):        240,
    ("CM", False, "420x297"):   210,
    ("CM", False, "11x17"):     216,
    ("CM", False, "Legal"):     133,
    ("CM", False, "A4"):         90,
    ("CM", False, "A4R"):       100,
    ("CM", False, "Letter"):     98,
    ("CM", False, "LetterR"):    90,
    ("CM", False, "203x254"):    78,
    ("CM", False, "127x178"):    21,
    ("CM", False, "4x6"):        18,
    ("CM", False, "10x15cm"):    12,
    ("CM", False, "postcard"):   10,
    # ---- ColorMunki + rig / double density (-h) --------------------
    ("CM", True,  "A2"):       1015,
    ("CM", True,  "594x420"):      966,
    ("CM", True,  "329x483"):   594,
    ("CM", True,  "483x329"):   578,
    ("CM", True,  "A3"):        460,
    ("CM", True,  "420x297"):   435,
    ("CM", True,  "11x17"):     456,
    ("CM", True,  "Legal"):     266,
    ("CM", True,  "A4"):        210,
    ("CM", True,  "A4R"):       180,
    ("CM", True,  "Letter"):    196,
    ("CM", True,  "LetterR"):   171,
    ("CM", True,  "203x254"):   156,
    ("CM", True,  "127x178"):    56,
    ("CM", True,  "4x6"):        30,
    ("CM", True,  "10x15cm"):    30,
    ("CM", True,  "postcard"):   30,
    # ---- SpectroScan (flatbed XY scanner) --------------------------
    # Re-measured via scripts/measure_ss_capacity.py against Argyll 3.5.0.
    # SS layout is independent of -L (flatbed reads individual patches,
    # not strips), so these values are identical to _PER_SHEET_CAPACITY_NO_LB.
    ("SS", False, "A2"):       4592,
    ("SS", False, "594x420"):     4617,
    ("SS", False, "329x483"):  2838,
    ("SS", False, "483x329"):  2860,
    ("SS", False, "A3"):       2166,
    ("SS", False, "420x297"):  2184,
    ("SS", False, "11x17"):    2088,
    ("SS", False, "Legal"):    1296,
    ("SS", False, "A4"):       1014,
    ("SS", False, "A4R"):      1026,
    ("SS", False, "Letter"):    999,
    ("SS", False, "LetterR"):  1008,
    ("SS", False, "203x254"):   825,
    ("SS", False, "127x178"):   308,
    ("SS", False, "4x6"):       209,
    ("SS", False, "10x15cm"):   180,
    ("SS", False, "postcard"):  180,
    # ---- SpectroScan + hexagon (-h): ~14% denser packing ------------
    # Measured via scripts/measure_ss_hex_capacity.py.
    ("SS", True,  "A2"):       5264,
    ("SS", True,  "594x420"):     5200,
    ("SS", True,  "329x483"):  3268,
    ("SS", True,  "483x329"):  3250,
    ("SS", True,  "A3"):       2470,
    ("SS", True,  "420x297"):  2520,
    ("SS", True,  "11x17"):    2345,
    ("SS", True,  "Legal"):    1430,
    ("SS", True,  "A4"):       1170,
    ("SS", True,  "A4R"):      1178,
    ("SS", True,  "Letter"):   1092,
    ("SS", True,  "LetterR"):  1120,
    ("SS", True,  "203x254"):   950,
    ("SS", True,  "127x178"):   350,
    ("SS", True,  "4x6"):       210,
    ("SS", True,  "10x15cm"):   210,
    ("SS", True,  "postcard"):  200,
}

# Baseline printtarg layout parameters these values were measured with
LOOKUP_BASELINE: dict[str, object] = {
    "-a": 1.0,
    "-L": True,
    "-m": 6,
    "-M": 6,
}

# Per-instrument default margin in mm. The original i1Pro's strip optics drift
# onto the bare paper edge when the last patch sits ~6 mm from it, ending the
# strip early ("not enough patches read"); bumping i1 to 10 mm reclaims the
# headroom. The i1Pro3+ (p3) doesn't need this, so it uses printtarg's native
# 6 mm default. CM/SS read individual patches and aren't affected.
INSTRUMENT_DEFAULT_MARGIN: dict[str, int] = {
    "i1": 10,
    "p3": 6,
    "CM": 6,
    "SS": 6,
    # THE CR30 GETS 5 mm, AND IT IS WORTH 22 PATCHES ON A4 PORTRAIT.
    #
    # A margin is the room an instrument needs to start and finish a strip. The
    # CR30 does not run strips: it is placed on one patch at a time, so it does
    # not need the run-up the others do. On the shared 6 mm a Guided A4 sheet
    # fits 374 patches; at 5 mm it fits 396, which is what the same chart built
    # in Manual gives. Measured through the app's own path, turned and not:
    #
    #     margin   turned   not turned
    #       4.0      414        390
    #       5.0      396        390
    #       6.0      374        390
    #       7.0      374        390
    #
    # The count is a step function of the margin and the two grids step at
    # different places, so 6 mm happens to be the one notch nearby where the
    # turn costs patches rather than gaining them. Guided has no margin box, so
    # a Guided user could not have found this for themselves (Basti, 2026-09-10:
    # "in guided the user can't influence the margin but i think it is ok if you
    # set it to 5 for this").
    #
    # A chart already built is unaffected: it rebuilds from its own stored
    # recipe, which carries the margin it used.
    "CR30": 5,
}

# Margins for which we have measured per-sheet capacity tables. Other margin
# values fall back to live binary search via workflow/chart_creator._binary_search.
SUPPORTED_MARGINS: tuple[int, ...] = (6, 10)

# Patch scales (-a flag) for which we have measured per-sheet capacity tables.
# Other scales fall back to live binary search.
SUPPORTED_PATCH_SCALES: tuple[float, ...] = (1.0, 0.95)

# i1Pro chart-layout presets exposed in the Preferences dialog. The setting
# `i1pro_default_preset` stores one of these keys; the tuple is (margin_mm,
# patch_scale). Applied only when the active instrument is "i1" — other
# instruments keep their existing defaults.
I1PRO_DEFAULT_PRESETS: dict[str, tuple[int, float]] = {
    "m6_a1.0":   (6,  1.0),
    "m10_a1.0":  (10, 1.0),
    "m10_a0.95": (10, 0.95),
}

I1PRO_PRESET_LABELS: dict[str, str] = {
    "m6_a1.0":   "−m 6  −a 1.0  (legacy)",
    "m10_a1.0":  "−m 10  −a 1.0",
    "m10_a0.95": "−m 10  −a 0.95  (default — denser packing)",
}

I1PRO_DEFAULT_PRESET_KEY: str = "m10_a0.95"


def i1_defaults_from_preset(preset_key: str) -> tuple[int, float]:
    """Return (margin_mm, patch_scale) for the given preset key.

    Unknown keys fall back to the recommended default (m10_a0.95).
    """
    return I1PRO_DEFAULT_PRESETS.get(preset_key, I1PRO_DEFAULT_PRESETS[I1PRO_DEFAULT_PRESET_KEY])

# Human-readable labels for UI combos
# ADDING AN INSTRUMENT? Read docs/adding_an_instrument.md and work through
# docs/adding_an_instrument_checklist.md first: they list every place an
# instrument is registered (this is one of them) and how each is tested.
INSTRUMENT_LABELS: dict[str, str] = {
    "i1": "i1Pro / i1Pro 2 / i1Pro 3",
    "p3": "i1Pro 3 Plus",
    "CM": "ColorMunki / i1Studio / ColorChecker Studio",
    "SS": "SpectroScan",
    "CR30": "CR30",
    "FD9": "FD-9",
    # X-Rite i1iO 2 table with an i1Pro 2 (Beta; offered only while
    # Preferences > Beta turns it on, `workflow.i1io.support`).
    "IO2": "i1iO 2 + i1Pro 2",
    # X-Rite i1iSis family (Beta; offered only while Preferences > Beta
    # turns it on, `workflow.isis.support`): ChromIQ's own layout, measured
    # in i1Profiler. It replaces the printtarg entry "isis", removed by the
    # owner's ruling of 2026-11-14 (REMOVED_INSTRUMENT_CODES below).
    "XRISIS": "i1iSis family",
    # Barbieri Spectro 100xy (Beta; offered only while Preferences > Beta
    # turns it on, `workflow.barbieri.support`): ChromIQ's own layout,
    # measured in Barbieri's own program.
    "B100XY": "Barbieri Spectro 100xy",
}

#: Instrument codes ChromIQ once offered and offers no more. A stored value
#: naming one (Save as Defaults, a preset, a target's settings, an old run's
#: meta.json) reads as no instrument, the i1Pro on A4, with one log line and
#: nothing written back until the person saves
#: (`ui.tabs.tab_chart._saved_beta_instrument_is_off`). No migration.
#:
#: * ``isis``, the printtarg entry "i1iSis (via i1Profiler)": removed by the
#:   owner's ruling of 2026-11-14 (Basti: "the isis entry without the beta
#:   option enabled is removed. and with the new option in beta the users get
#:   the new improved isis/xl entry"). ``isis`` lives on as the model FAMILY
#:   of imported measurements (`INSTRUMENT_MODEL_WORDS`).
REMOVED_INSTRUMENT_CODES: frozenset[str] = frozenset({"isis"})

#: Names for instrument FAMILIES that are no Create Chart entry (an imported
#: i1iSis measurement), for `instrument_mismatch`.
_FAMILY_LABELS: dict[str, str] = {"isis": "i1iSis"}

# ChromIQ-only sentinel instrument codes that must NOT be passed to printtarg.
# These represent devices ChromIQ supports through an external workflow.
#
# The CR30 is NOT here, deliberately (#159). printtarg must never see it either
# - but this set also HIDES its members from the Guided instrument combo
# (tab_chart.py:3406-3408), because for an i1iSis the layout is recomputed by
# i1Profiler and there is nothing for Guided to optimise. A CR30 chart IS laid
# out by our own engine, and Guided is exactly where a first-time user picks it,
# so hiding it would be wrong. printtarg is kept away from the CR30 by forcing
# the layout engine instead - chart_creator._should_use_engine / _printtarg_args.
#
# EMPTY since 2026-11-14: its one member, the i1iSis printtarg entry, was
# removed by the owner's ruling (REMOVED_INSTRUMENT_CODES). Kept, so its
# readers stay valid for a later instrument of this kind.
EXTERNAL_INSTRUMENTS: frozenset[str] = frozenset()

PAPER_SIZES: list[str] = [
    "A2", "594x420",
    "329x483", "483x329",
    "A3", "420x297",
    "11x17", "Legal",
    "A4", "A4R",
    "Letter", "LetterR",
    "203x254", "127x178", "4x6",
    # 4.3.10 (jctay 149803, Basti 2026-10-23): what many printers sold for
    # 4 x 6 in photos really print. Codes of their own, so "4x6" and every
    # custom "100x150" chart keep exactly what they were.
    "10x15cm", "postcard",
]

# Paper sizes hidden in guided mode for specific instruments.
# A2 / A3 / A3+ portrait excluded for i1/p3: landscape variants (594x420 /
# 420x297 / 483x329) have substantially more capacity on a strip reader.
# Smallest photo formats excluded for p3: patch counts too low for a usable profile.
# A2 landscape (594x420) hidden for SS: the SpectroScan's flatbed bed can't reach
# the far edge of a 594 mm-wide sheet, so only A2 portrait is offered.
# CM is absent from this map: it shows every paper, including both A2 orientations.
EXCLUDED_PAPERS: dict[str, set[str]] = {
    "i1": {"A2", "A3", "329x483"},
    "p3": {"A2", "A3", "329x483", "127x178", "4x6", "10x15cm", "postcard"},
    "SS": {"594x420"},
}

# When the selected paper becomes excluded on instrument switch, use this fallback.
PAPER_FALLBACK: dict[str, str] = {
    "A2":      "594x420",
    "594x420": "A2",
    "A3":      "420x297",
    "329x483": "483x329",
    "127x178": "A4",
    "4x6":     "A4",
    "10x15cm": "A4",
    "postcard": "A4",
}

PAPER_LABELS: dict[str, str] = {
    "A2":      "A2 (420 × 594 mm) Portrait",
    "594x420": "A2 (594 × 420 mm) Landscape",
    "329x483": "A3+ (329 × 483 mm) Portrait",
    "483x329": "A3+ (483 × 329 mm) Landscape",
    "A3":      "A3 (297 × 420 mm) Portrait",
    "420x297": "A3 (420 × 297 mm) Landscape",
    "11x17":   "Tabloid / 11 × 17\"",
    "Legal":   "Legal (8.5 × 14\")",
    "A4":      "A4 (210 × 297 mm) Portrait",
    "A4R":     "A4 (297 × 210 mm) Landscape",
    "Letter":  "Letter (8.5 × 11\") Portrait",
    "LetterR": "Letter (11 × 8.5\") Landscape",
    "203x254": "8×10\" (203 × 254 mm)",
    "127x178": "5×7\" (127 × 178 mm)",
    "4x6":     "4×6\" (102 × 152 mm)",
    "10x15cm": "10 × 15 cm (100 × 150 mm) Portrait",
    "postcard": "Postcard (100 × 148 mm) Portrait",
}

#: The two photo papers' names are words, so they are translated too (the
#: rest of a dropdown row is a size or an English paper name).
_PAPER_NAME_WORDS: dict[str, str] = {
    "10x15cm": "10 × 15 cm (100 × 150 mm)",
    "postcard": "Postcard (100 × 148 mm)",
}
#: ...and a generated chart's name spells them as their millimetres, as Knut's
#: own 10 x 15 cm presets always have ("100x150mm-600p-4pages-Portrait").
_PAPER_NAME_TOKENS: dict[str, str] = {
    "10x15cm": "100x150mm",
    "postcard": "100x148mm",
}

#: A custom paper size as the Custom size boxes spell it: two numbers in
#: MILLIMETRES. Only a size the paper table does not already name reaches this
#: pattern — ``4x6`` and ``11x17`` are inch designations with their own labels.
_CUSTOM_MM_SIZE = re.compile(r"^\d+(?:\.\d+)?x\d+(?:\.\d+)?$")


def paper_display_label(code: str) -> str:
    """The paper list's label as a READER sees it (B8-1640).

    ``PAPER_LABELS`` stays English: chart and profile names, the printed
    sheet's stamp and every parser read it. Only the orientation word at the
    end of a dropdown row is translated here, so "A4 (210 × 297 mm) Portrait"
    reads "… Hochformat" in German while the combo's data stays the code.
    """
    from core.i18n import tr
    label = PAPER_LABELS.get(code, code)
    if code == "10x15cm":
        return tr("10 × 15 cm (100 × 150 mm)") + " " + tr("Portrait")
    if code == "postcard":
        return tr("Postcard (100 × 148 mm)") + " " + tr("Portrait")
    # Two literals, not a variable: the catalogue extractor cannot see what a
    # tr(variable) will be asked for.
    if label.endswith(" Portrait"):
        return label[:-len("Portrait")] + tr("Portrait")
    if label.endswith(" Landscape"):
        return label[:-len("Landscape")] + tr("Landscape")
    return label


def paper_name_token(code: str) -> str:
    """A filesystem-safe, readable paper token for generated chart/profile names
    (#68, Knut). Named sizes use their short name with special characters made
    safe — ``+`` → ``Plus`` (A3+ → A3Plus), ``"`` → ``in`` (8×10" → 8x10in),
    ``×`` → ``x`` — and any " / " alias is dropped (Tabloid / 11 × 17" → Tabloid).
    The ``+`` and ``"`` are kept only in the dropdown labels, never in
    names/folders.

    A CUSTOM ``WxH`` SIZE CARRIES ITS UNIT. Knut, 2026-09-11: *"you forgot the
    mm in the custom paper size in the name, as used in the presets given. The
    generator should thus give the name … i1Pro-100x150mm-600p-4pages-Portrait"*.
    The Custom size boxes are labelled "Custom size (mm):" and printtarg's
    ``-p<W>x<H>`` is millimetres, so the number pair means nothing else — and
    his own preset names ("100x150mm-600p-4pages-Portrait-w7.5mm") have said so
    since they were written. A size the table already names is unaffected: ``4x6``
    and ``11x17`` are INCH designations and resolve through their labels above,
    never through the millimetre branch.
    """
    if code in _PAPER_NAME_TOKENS:
        return _PAPER_NAME_TOKENS[code]
    label = PAPER_LABELS.get(code)
    if not label:
        token = str(code).strip()
        return f"{token}mm" if _CUSTOM_MM_SIZE.match(token) else token
    token = label.split(" (")[0].split(" / ")[0].strip()
    token = (token.replace("×", "x").replace(" ", "")
                  .replace("+", "Plus")
                  .replace("”", "in").replace("“", "in").replace('"', "in"))
    return token or code


def orientation_word(width: float, height: float) -> str:
    """The orientation token a generated chart/preset name carries for a sheet
    of *width* × *height*, in the same unit for both.

    Knut, 2026-09-10, on the custom paper size: *"we can automatically detect
    'Portrait' or 'Landscape' and add that to the name. If first parameter,
    which is the page width, is smaller than the second parameter, which is the
    height, then we have Portrait. If opposite, width larger than height, then
    we have Landscape."* And 2026-09-11, closing the one case he had not ruled
    on: *"when both Custom size boxes are the same, say 'Square' instead of
    Portrait or Landscape."*

    The three words are fixed ASCII identifiers, NOT translated: they go into a
    folder name, a file stem and the "Chart layout" line stamped on the sheet,
    and a name that changed with the interface language would not find its own
    project again.

    One function rather than a rule written out at each name generator, because
    there are two of them — Create Chart's ``_suggest_target_name`` and the
    patch-set editor's ``_suggest_chart_name`` — and they disagreed: a square
    page got no word from the first and "Portrait" from the second.
    """
    if width == height:
        return "Square"
    return "Landscape" if width > height else "Portrait"


def i1io_orientation_word(width: float, height: float) -> str:
    """The orientation token for an i1iO table chart (its Beta on): the sheet
    is laid across the table and the chart is a landscape chart whatever way
    round the paper code names the sheet, so "Landscape", or "Square" for a
    page with two equal sides (P3, Knut's test of 4.3.91, point K5: his
    presets were named "...-Portrait" for charts he sees landscape). Used by
    both name generators, as `orientation_word` is."""
    return orientation_word(max(width, height), min(width, height))


# printtarg -p argument for each paper key
PAPER_PRINTTARG_ARG: dict[str, str] = {
    "A2":      "A2",
    "594x420": "594x420",
    "329x483": "329x483",
    "483x329": "483x329",
    "A3":      "A3",
    "420x297": "420x297",
    "11x17":   "11x17",
    "Legal":   "Legal",
    "A4":      "A4",
    "A4R":     "A4R",
    "Letter":  "Letter",
    "LetterR": "LetterR",
    "203x254": "203x254",
    "127x178": "127x178",
    "4x6":     "4x6",
    "10x15cm": "100x150",
    "postcard": "100x148",
}


# Per-sheet capacity WITHOUT the -L flag (left clip border present).
# Measured with: printtarg -i<instr> -p<paper> -t300 <file>  (no -L)
# For CM the values are identical to the -L baseline (-L has no effect on CM layout).
# For SS (flatbed) the no-LB values are the same as with-L for these paper sizes.
_PER_SHEET_CAPACITY_NO_LB: dict[tuple[str, bool, str], int] = {
    # ---- i1Pro / i1Pro 2 / i1Pro 3 --------------------------------
    ("i1", False, "A2"):        986,
    ("i1", False, "594x420"):     1449,
    ("i1", False, "329x483"):   756,
    ("i1", False, "483x329"):  1155,
    ("i1", False, "A3"):        670,
    ("i1", False, "420x297"):   986,
    ("i1", False, "11x17"):     628,
    ("i1", False, "Legal"):     460,
    ("i1", False, "A4"):        441,
    ("i1", False, "A4R"):       506,
    ("i1", False, "Letter"):    460,
    ("i1", False, "LetterR"):   476,
    ("i1", False, "203x254"):   400,
    ("i1", False, "127x178"):   143,
    ("i1", False, "4x6"):        80,
    ("i1", False, "10x15cm"):    70,
    ("i1", False, "postcard"):   70,
    # ---- i1Pro 3 Plus (measured with -i3p; ~5× fewer per sheet than i1) --------
    ("p3", False, "A2"):        207,
    ("p3", False, "594x420"):      306,
    ("p3", False, "329x483"):   162,
    ("p3", False, "483x329"):   243,
    ("p3", False, "A3"):        144,
    ("p3", False, "420x297"):   207,
    ("p3", False, "11x17"):     135,
    ("p3", False, "Legal"):      99,
    ("p3", False, "A4"):         90,
    ("p3", False, "A4R"):       112,
    ("p3", False, "Letter"):     99,
    ("p3", False, "LetterR"):   105,
    ("p3", False, "203x254"):    90,
    ("p3", False, "127x178"):    25,
    ("p3", False, "4x6"):        16,
    ("p3", False, "10x15cm"):    12,
    ("p3", False, "postcard"):   12,
    # ---- ColorMunki / i1Studio / ColorChecker Studio — standard ----
    # -L has no effect on CM layout; values identical to with-L baseline
    ("CM", False, "A2"):        490,
    ("CM", False, "594x420"):      480,
    ("CM", False, "329x483"):   308,
    ("CM", False, "483x329"):   288,
    ("CM", False, "A3"):        240,
    ("CM", False, "420x297"):   210,
    ("CM", False, "11x17"):     216,
    ("CM", False, "Legal"):     133,
    ("CM", False, "A4"):         90,
    ("CM", False, "A4R"):       100,
    ("CM", False, "Letter"):     98,
    ("CM", False, "LetterR"):    90,
    ("CM", False, "203x254"):    78,
    ("CM", False, "127x178"):    21,
    ("CM", False, "4x6"):        18,
    ("CM", False, "10x15cm"):    12,
    ("CM", False, "postcard"):   10,
    # ---- ColorMunki + rig / double density (-h) --------------------
    ("CM", True,  "A2"):       1015,
    ("CM", True,  "594x420"):      966,
    ("CM", True,  "329x483"):   594,
    ("CM", True,  "483x329"):   578,
    ("CM", True,  "A3"):        460,
    ("CM", True,  "420x297"):   435,
    ("CM", True,  "11x17"):     456,
    ("CM", True,  "Legal"):     266,
    ("CM", True,  "A4"):        210,
    ("CM", True,  "A4R"):       180,
    ("CM", True,  "Letter"):    196,
    ("CM", True,  "LetterR"):   171,
    ("CM", True,  "203x254"):   156,
    ("CM", True,  "127x178"):    56,
    ("CM", True,  "4x6"):        30,
    ("CM", True,  "10x15cm"):    30,
    ("CM", True,  "postcard"):   30,
    # ---- SpectroScan (flatbed XY scanner) --------------------------
    # Re-measured via scripts/measure_ss_capacity.py against Argyll 3.5.0.
    # -L has no effect on SS layout — values identical to the with-L table.
    ("SS", False, "A2"):       4592,
    ("SS", False, "594x420"):     4617,
    ("SS", False, "329x483"):  2838,
    ("SS", False, "483x329"):  2860,
    ("SS", False, "A3"):       2166,
    ("SS", False, "420x297"):  2184,
    ("SS", False, "11x17"):    2088,
    ("SS", False, "Legal"):    1296,
    ("SS", False, "A4"):       1014,
    ("SS", False, "A4R"):      1026,
    ("SS", False, "Letter"):    999,
    ("SS", False, "LetterR"):  1008,
    ("SS", False, "203x254"):   825,
    ("SS", False, "127x178"):   308,
    ("SS", False, "4x6"):       209,
    ("SS", False, "10x15cm"):   180,
    ("SS", False, "postcard"):  180,
    # ---- SpectroScan + hexagon (-h): -L is still a no-op on SS ------
    ("SS", True,  "A2"):       5264,
    ("SS", True,  "594x420"):     5200,
    ("SS", True,  "329x483"):  3268,
    ("SS", True,  "483x329"):  3250,
    ("SS", True,  "A3"):       2470,
    ("SS", True,  "420x297"):  2520,
    ("SS", True,  "11x17"):    2345,
    ("SS", True,  "Legal"):    1430,
    ("SS", True,  "A4"):       1170,
    ("SS", True,  "A4R"):      1178,
    ("SS", True,  "Letter"):   1092,
    ("SS", True,  "LetterR"):  1120,
    ("SS", True,  "203x254"):   950,
    ("SS", True,  "127x178"):   350,
    ("SS", True,  "4x6"):       210,
    ("SS", True,  "10x15cm"):   210,
    ("SS", True,  "postcard"):  200,
}


# ---------------------------------------------------------------------------
# Per-sheet capacity at margin = 10 mm (-m10 -M10), for i1 / p3 only.
# CM and SS keep their margin=6 tables (their default margin doesn't change).
# Measured by scripts/measure_margin10_capacity.py.
# ---------------------------------------------------------------------------

# Measured values (scripts/measure_margin10_capacity.py against Argyll 3.5.0).
# i1's 127x178 and 4x6 at margin=10 were later measured directly (targen +
# printtarg) and DO fit a single strip, so they're included here. They remain
# omitted on p3: margin=10 leaves no room for a single i1Pro3+ strip on those
# paper sizes, so query_patches returns None and the chart workflow falls back
# to live binary search.
_PER_SHEET_CAPACITY_M10: dict[tuple[str, bool, str], int] = {
    # ---- i1Pro / i1Pro 2 / i1Pro 3 --------------------------------
    ("i1", False, "A2"):       1029,
    ("i1", False, "594x420"):     1491,
    ("i1", False, "329x483"):   798,
    ("i1", False, "483x329"):  1197,
    ("i1", False, "A3"):        714,
    ("i1", False, "420x297"):  1029,
    ("i1", False, "11x17"):     651,
    ("i1", False, "Legal"):     483,
    ("i1", False, "A4"):        483,
    ("i1", False, "A4R"):       510,
    ("i1", False, "Letter"):    483,
    ("i1", False, "LetterR"):   496,
    ("i1", False, "203x254"):   418,
    ("i1", False, "127x178"):   144,
    ("i1", False, "4x6"):        90,
    ("i1", False, "10x15cm"):    90,
    ("i1", False, "postcard"):   90,
    # ---- i1Pro 3 Plus ---------------------------------------------
    ("p3", False, "A2"):        216,
    ("p3", False, "594x420"):      315,
    ("p3", False, "329x483"):   171,
    ("p3", False, "483x329"):   252,
    ("p3", False, "A3"):        153,
    ("p3", False, "420x297"):   216,
    ("p3", False, "11x17"):     135,
    ("p3", False, "Legal"):      99,
    ("p3", False, "A4"):         99,
    ("p3", False, "A4R"):       102,
    ("p3", False, "Letter"):     99,
    ("p3", False, "LetterR"):   105,
    ("p3", False, "203x254"):    88,
}

_PER_SHEET_CAPACITY_M10_NO_LB: dict[tuple[str, bool, str], int] = {
    # ---- i1Pro / i1Pro 2 / i1Pro 3 --------------------------------
    ("i1", False, "A2"):        987,
    ("i1", False, "594x420"):     1449,
    ("i1", False, "329x483"):   756,
    ("i1", False, "483x329"):  1155,
    ("i1", False, "A3"):        672,
    ("i1", False, "420x297"):   987,
    ("i1", False, "11x17"):     609,
    ("i1", False, "Legal"):     441,
    ("i1", False, "A4"):        441,
    ("i1", False, "A4R"):       480,
    ("i1", False, "Letter"):    441,
    ("i1", False, "LetterR"):   464,
    ("i1", False, "203x254"):   380,
    ("i1", False, "127x178"):   120,
    ("i1", False, "4x6"):        70,
    ("i1", False, "10x15cm"):    70,
    ("i1", False, "postcard"):   70,
    # ---- i1Pro 3 Plus ---------------------------------------------
    ("p3", False, "A2"):        207,
    ("p3", False, "594x420"):      306,
    ("p3", False, "329x483"):   162,
    ("p3", False, "483x329"):   243,
    ("p3", False, "A3"):        144,
    ("p3", False, "420x297"):   207,
    ("p3", False, "11x17"):     126,
    ("p3", False, "Legal"):      90,
    ("p3", False, "A4"):         90,
    ("p3", False, "A4R"):        96,
    ("p3", False, "Letter"):     90,
    ("p3", False, "LetterR"):    98,
    ("p3", False, "203x254"):    80,
}


# ---------------------------------------------------------------------------
# Per-sheet capacity at patch-scale -a 0.95.
# i1 / p3 measured by scripts/measure_scale095_capacity.py (with m=6 and m=10).
# CM (both -h states) measured by scripts/measure_scale095_cm_capacity.py at m=6.
# SS isn't covered — falls back to live binary search at -a 0.95.
# ---------------------------------------------------------------------------

_PER_SHEET_CAPACITY_A095: dict[tuple[str, bool, str], int] = {
    # ---- i1Pro / i1Pro 2 / i1Pro 3 --------------------------------
    ("i1", False, "A2"):       1166,
    ("i1", False, "594x420"):     1650,
    ("i1", False, "329x483"):   902,
    ("i1", False, "483x329"):  1342,
    ("i1", False, "A3"):        792,
    ("i1", False, "420x297"):  1166,
    ("i1", False, "11x17"):     748,
    ("i1", False, "Legal"):     572,
    ("i1", False, "A4"):        550,
    ("i1", False, "A4R"):       576,
    ("i1", False, "Letter"):    572,
    ("i1", False, "LetterR"):   578,
    ("i1", False, "203x254"):   504,
    ("i1", False, "127x178"):   182,
    ("i1", False, "4x6"):       121,
    ("i1", False, "10x15cm"):   110,
    ("i1", False, "postcard"):  100,
    # ---- i1Pro 3 Plus ---------------------------------------------
    ("p3", False, "A2"):        260,
    ("p3", False, "594x420"):      370,
    ("p3", False, "329x483"):   200,
    ("p3", False, "483x329"):   300,
    ("p3", False, "A3"):        180,
    ("p3", False, "420x297"):   260,
    ("p3", False, "11x17"):     170,
    ("p3", False, "Legal"):     130,
    ("p3", False, "A4"):        120,
    ("p3", False, "A4R"):       126,
    ("p3", False, "Letter"):    130,
    ("p3", False, "LetterR"):   119,
    ("p3", False, "203x254"):   108,
    ("p3", False, "127x178"):    35,
    ("p3", False, "4x6"):        20,
    ("p3", False, "10x15cm"):    20,
    ("p3", False, "postcard"):   20,
    # ---- ColorMunki / i1Studio / ColorChecker Studio — standard ----
    # -L has no effect on CM layout; values identical to no-LB table.
    ("CM", False, "A2"):        555,
    ("CM", False, "594x420"):      525,
    ("CM", False, "329x483"):   319,
    ("CM", False, "483x329"):   306,
    ("CM", False, "A3"):        250,
    ("CM", False, "420x297"):   240,
    ("CM", False, "11x17"):     234,
    ("CM", False, "Legal"):     140,
    ("CM", False, "A4"):        112,
    ("CM", False, "A4R"):       100,
    ("CM", False, "Letter"):    105,
    ("CM", False, "LetterR"):    99,
    ("CM", False, "203x254"):    78,
    ("CM", False, "127x178"):    32,
    # ("CM", False, "4x6") omitted: infeasible at -a 0.95
    # ---- ColorMunki + rig / double density (-h) --------------------
    ("CM", True,  "A2"):       1110,
    ("CM", True,  "594x420"):     1056,
    ("CM", True,  "329x483"):   667,
    ("CM", True,  "483x329"):   630,
    ("CM", True,  "A3"):        504,
    ("CM", True,  "420x297"):   480,
    ("CM", True,  "11x17"):     500,
    ("CM", True,  "Legal"):     300,
    ("CM", True,  "A4"):        224,
    ("CM", True,  "A4R"):       210,
    ("CM", True,  "Letter"):    225,
    ("CM", True,  "LetterR"):   200,
    ("CM", True,  "203x254"):   182,
    ("CM", True,  "127x178"):    56,
    ("CM", True,  "4x6"):        36,
    ("CM", True,  "10x15cm"):    30,
    ("CM", True,  "postcard"):   30,
}

_PER_SHEET_CAPACITY_A095_NO_LB: dict[tuple[str, bool, str], int] = {
    # ---- i1Pro / i1Pro 2 / i1Pro 3 --------------------------------
    ("i1", False, "A2"):       1100,
    ("i1", False, "594x420"):     1606,
    ("i1", False, "329x483"):   836,
    ("i1", False, "483x329"):  1276,
    ("i1", False, "A3"):        748,
    ("i1", False, "420x297"):  1100,
    ("i1", False, "11x17"):     682,
    ("i1", False, "Legal"):     506,
    ("i1", False, "A4"):        484,
    ("i1", False, "A4R"):       544,
    ("i1", False, "Letter"):    506,
    ("i1", False, "LetterR"):   527,
    ("i1", False, "203x254"):   441,
    ("i1", False, "127x178"):   143,
    ("i1", False, "4x6"):        88,
    ("i1", False, "10x15cm"):    88,
    ("i1", False, "postcard"):   80,
    # ---- i1Pro 3 Plus ---------------------------------------------
    ("p3", False, "A2"):        250,
    ("p3", False, "594x420"):      360,
    ("p3", False, "329x483"):   190,
    ("p3", False, "483x329"):   290,
    ("p3", False, "A3"):        170,
    ("p3", False, "420x297"):   250,
    ("p3", False, "11x17"):     150,
    ("p3", False, "Legal"):     110,
    ("p3", False, "A4"):        110,
    ("p3", False, "A4R"):       119,
    ("p3", False, "Letter"):    110,
    ("p3", False, "LetterR"):   105,
    ("p3", False, "203x254"):    90,
    ("p3", False, "127x178"):    25,
    # ("p3", False, "4x6") omitted: infeasible at -a 0.95 without -L
    # ---- ColorMunki / i1Studio / ColorChecker Studio — standard ----
    # -L has no effect on CM layout; values identical to with-L table.
    ("CM", False, "A2"):        555,
    ("CM", False, "594x420"):      525,
    ("CM", False, "329x483"):   319,
    ("CM", False, "483x329"):   306,
    ("CM", False, "A3"):        250,
    ("CM", False, "420x297"):   240,
    ("CM", False, "11x17"):     234,
    ("CM", False, "Legal"):     140,
    ("CM", False, "A4"):        112,
    ("CM", False, "A4R"):       100,
    ("CM", False, "Letter"):    105,
    ("CM", False, "LetterR"):    99,
    ("CM", False, "203x254"):    78,
    ("CM", False, "127x178"):    32,
    # ("CM", False, "4x6") omitted: infeasible at -a 0.95
    # ---- ColorMunki + rig / double density (-h) --------------------
    ("CM", True,  "A2"):       1110,
    ("CM", True,  "594x420"):     1056,
    ("CM", True,  "329x483"):   667,
    ("CM", True,  "483x329"):   630,
    ("CM", True,  "A3"):        504,
    ("CM", True,  "420x297"):   480,
    ("CM", True,  "11x17"):     500,
    ("CM", True,  "Legal"):     300,
    ("CM", True,  "A4"):        224,
    ("CM", True,  "A4R"):       210,
    ("CM", True,  "Letter"):    225,
    ("CM", True,  "LetterR"):   200,
    ("CM", True,  "203x254"):   182,
    ("CM", True,  "127x178"):    56,
    ("CM", True,  "4x6"):        36,
    ("CM", True,  "10x15cm"):    30,
    ("CM", True,  "postcard"):   30,
}

_PER_SHEET_CAPACITY_A095_M10: dict[tuple[str, bool, str], int] = {
    # ---- i1Pro / i1Pro 2 / i1Pro 3 --------------------------------
    ("i1", False, "A2"):       1122,
    ("i1", False, "594x420"):     1628,
    ("i1", False, "329x483"):   880,
    ("i1", False, "483x329"):  1320,
    ("i1", False, "A3"):        770,
    ("i1", False, "420x297"):  1122,
    ("i1", False, "11x17"):     726,
    ("i1", False, "Legal"):     550,
    ("i1", False, "A4"):        528,
    ("i1", False, "A4R"):       560,
    ("i1", False, "Letter"):    550,
    ("i1", False, "LetterR"):   561,
    ("i1", False, "203x254"):   460,
    ("i1", False, "127x178"):   169,
    ("i1", False, "4x6"):       100,
    ("i1", False, "10x15cm"):    90,
    ("i1", False, "postcard"):   90,
    # ---- i1Pro 3 Plus ---------------------------------------------
    ("p3", False, "A2"):        250,
    ("p3", False, "594x420"):      370,
    ("p3", False, "329x483"):   200,
    ("p3", False, "483x329"):   300,
    ("p3", False, "A3"):        170,
    ("p3", False, "420x297"):   250,
    ("p3", False, "11x17"):     160,
    ("p3", False, "Legal"):     120,
    ("p3", False, "A4"):        120,
    ("p3", False, "A4R"):       119,
    ("p3", False, "Letter"):    120,
    ("p3", False, "LetterR"):   112,
    ("p3", False, "203x254"):    99,
    # 127x178 / 4x6 omitted: infeasible at margin=10
}

_PER_SHEET_CAPACITY_A095_M10_NO_LB: dict[tuple[str, bool, str], int] = {
    # ---- i1Pro / i1Pro 2 / i1Pro 3 --------------------------------
    ("i1", False, "A2"):       1078,
    ("i1", False, "594x420"):     1584,
    ("i1", False, "329x483"):   814,
    ("i1", False, "483x329"):  1276,
    ("i1", False, "A3"):        726,
    ("i1", False, "420x297"):  1078,
    ("i1", False, "11x17"):     682,
    ("i1", False, "Legal"):     506,
    ("i1", False, "A4"):        484,
    ("i1", False, "A4R"):       528,
    ("i1", False, "Letter"):    506,
    ("i1", False, "LetterR"):   527,
    ("i1", False, "203x254"):   420,
    ("i1", False, "127x178"):   143,
    ("i1", False, "4x6"):        70,
    ("i1", False, "10x15cm"):    70,
    ("i1", False, "postcard"):   70,
    # ---- i1Pro 3 Plus ---------------------------------------------
    ("p3", False, "A2"):        240,
    ("p3", False, "594x420"):      360,
    ("p3", False, "329x483"):   180,
    ("p3", False, "483x329"):   290,
    ("p3", False, "A3"):        160,
    ("p3", False, "420x297"):   240,
    ("p3", False, "11x17"):     150,
    ("p3", False, "Legal"):     110,
    ("p3", False, "A4"):        110,
    ("p3", False, "A4R"):       112,
    ("p3", False, "Letter"):    110,
    ("p3", False, "LetterR"):   105,
    ("p3", False, "203x254"):    90,
    # 127x178 / 4x6 omitted: infeasible at margin=10
}


# ---------------------------------------------------------------------------
# Triple-density mode: ColorMunki + rig, but chart laid out as i1Pro
# (printtarg -ii1 -a1.3 -m5 -M5 -P) so the ColorMunki reads a much denser
# i1-style strip layout. Keyed by paper alone since the instrument is fixed
# (CM) and double-density is mutually exclusive with triple-density.
# Measured via scripts/measure_triple_density_capacity.py.
# ---------------------------------------------------------------------------

_PER_SHEET_CAPACITY_TRIPLE: dict[str, int] = {
    # Measured via scripts/measure_triple_density_capacity.py against Argyll 3.5.0.
    "A2":      1482,
    "594x420": 1485,
    "329x483":  930,
    "483x329":  900,
    "A3":       729,
    "420x297":  684,
    "11x17":    675,
    "Legal":    418,
    "A4":       324,
    "A4R":      324,
    "Letter":   323,
    "LetterR":  300,
    "203x254":  270,
    "127x178":  100,
    "4x6":       64,
    "10x15cm":   64,
    "postcard":  64,
}

_PER_SHEET_CAPACITY_TRIPLE_NO_LB: dict[str, int] = {
    # Measured via scripts/measure_triple_density_capacity.py against Argyll 3.5.0.
    "A2":      1404,
    "594x420": 1431,
    "329x483":  868,
    "483x329":  840,
    "A3":       675,
    "420x297":  648,
    "11x17":    621,
    "Legal":    374,
    "A4":       288,
    "A4R":      300,
    "Letter":   289,
    "LetterR":  276,
    "203x254":  240,
    "127x178":   80,
    "4x6":       48,
    "10x15cm":   48,
    "postcard":  48,
}


# ---------------------------------------------------------------------------
# Per-sheet capacity with -P (no strip-length limit) for i1 / p3.
# -P removes printtarg's ~250mm strip-length cap so each strip runs full-bleed,
# adding roughly 5-30% patches on small papers and up to 2.5× on large papers
# where the cap previously bit hard. CM and SS read individual patches so -P
# is meaningless for them.
# Measured via scripts/measure_no_strip_limit_capacity.py against Argyll 3.5.0.
# ---------------------------------------------------------------------------

_PER_SHEET_CAPACITY_P: dict[tuple[str, bool, str], int] = {
    # ---- i1Pro / i1Pro 2 / i1Pro 3 --------------------------------
    ("i1", False, "A2"):       2500,
    ("i1", False, "594x420"):     2520,
    ("i1", False, "329x483"):  1560,
    ("i1", False, "483x329"):  1508,
    ("i1", False, "A3"):       1225,
    ("i1", False, "420x297"):  1150,
    ("i1", False, "11x17"):    1152,
    ("i1", False, "Legal"):     696,
    ("i1", False, "A4"):        552,
    ("i1", False, "A4R"):       560,
    ("i1", False, "Letter"):    528,
    ("i1", False, "LetterR"):   512,
    ("i1", False, "203x254"):   460,
    ("i1", False, "127x178"):   169,
    ("i1", False, "4x6"):       100,
    ("i1", False, "10x15cm"):   100,
    ("i1", False, "postcard"):  100,
    # ---- i1Pro 3 Plus ---------------------------------------------
    ("p3", False, "A2"):        600,
    ("p3", False, "594x420"):      576,
    ("p3", False, "329x483"):   361,
    ("p3", False, "483x329"):   348,
    ("p3", False, "A3"):        272,
    ("p3", False, "420x297"):   275,
    ("p3", False, "11x17"):     272,
    ("p3", False, "Legal"):     156,
    ("p3", False, "A4"):        132,
    ("p3", False, "A4R"):       119,
    ("p3", False, "Letter"):    120,
    ("p3", False, "LetterR"):   112,
    ("p3", False, "203x254"):    99,
    ("p3", False, "127x178"):    30,
    ("p3", False, "4x6"):        20,
    ("p3", False, "10x15cm"):    20,
    ("p3", False, "postcard"):   20,
}

_PER_SHEET_CAPACITY_NO_LB_P: dict[tuple[str, bool, str], int] = {
    # ---- i1Pro / i1Pro 2 / i1Pro 3 --------------------------------
    ("i1", False, "A2"):       2350,
    ("i1", False, "594x420"):     2415,
    ("i1", False, "329x483"):  1440,
    ("i1", False, "483x329"):  1430,
    ("i1", False, "A3"):       1120,
    ("i1", False, "420x297"):  1081,
    ("i1", False, "11x17"):    1080,
    ("i1", False, "Legal"):     638,
    ("i1", False, "A4"):        483,
    ("i1", False, "A4R"):       512,
    ("i1", False, "Letter"):    484,
    ("i1", False, "LetterR"):   480,
    ("i1", False, "203x254"):   400,
    ("i1", False, "127x178"):   143,
    ("i1", False, "4x6"):        80,
    ("i1", False, "10x15cm"):    70,
    ("i1", False, "postcard"):   70,
    # ---- i1Pro 3 Plus ---------------------------------------------
    ("p3", False, "A2"):        552,
    ("p3", False, "594x420"):      544,
    ("p3", False, "329x483"):   342,
    ("p3", False, "483x329"):   324,
    ("p3", False, "A3"):        256,
    ("p3", False, "420x297"):   253,
    ("p3", False, "11x17"):     255,
    ("p3", False, "Legal"):     143,
    ("p3", False, "A4"):        110,
    ("p3", False, "A4R"):       112,
    ("p3", False, "Letter"):    110,
    ("p3", False, "LetterR"):   105,
    ("p3", False, "203x254"):    90,
    ("p3", False, "127x178"):    25,
    # ("p3", False, "4x6") omitted: infeasible at -P
}

_PER_SHEET_CAPACITY_M10_P: dict[tuple[str, bool, str], int] = {
    # ---- i1Pro / i1Pro 2 / i1Pro 3 --------------------------------
    ("i1", False, "A2"):       2450,
    ("i1", False, "594x420"):     2414,
    ("i1", False, "329x483"):  1520,
    ("i1", False, "483x329"):  1482,
    ("i1", False, "A3"):       1156,
    ("i1", False, "420x297"):  1127,
    ("i1", False, "11x17"):    1085,
    ("i1", False, "Legal"):     644,
    ("i1", False, "A4"):        529,
    ("i1", False, "A4R"):       510,
    ("i1", False, "Letter"):    483,
    ("i1", False, "LetterR"):   496,
    ("i1", False, "203x254"):   418,
    # 127x178 / 4x6 fit at margin=10 *with -P* (measured); they remain
    # infeasible only in the non-P M10 tables.
    ("i1", False, "127x178"):   144,
    ("i1", False, "4x6"):        90,
    ("i1", False, "10x15cm"):    90,
    ("i1", False, "postcard"):   90,
    # ---- i1Pro 3 Plus ---------------------------------------------
    ("p3", False, "A2"):        576,
    ("p3", False, "594x420"):      560,
    ("p3", False, "329x483"):   361,
    ("p3", False, "483x329"):   336,
    ("p3", False, "A3"):        272,
    ("p3", False, "420x297"):   240,
    ("p3", False, "11x17"):     240,
    ("p3", False, "Legal"):     143,
    ("p3", False, "A4"):        110,
    ("p3", False, "A4R"):       102,
    ("p3", False, "Letter"):    110,
    ("p3", False, "LetterR"):   105,
    ("p3", False, "203x254"):    88,
    # 127x178 / 4x6 omitted: infeasible at margin=10
}

_PER_SHEET_CAPACITY_M10_NO_LB_P: dict[tuple[str, bool, str], int] = {
    # ---- i1Pro / i1Pro 2 / i1Pro 3 --------------------------------
    ("i1", False, "A2"):       2350,
    ("i1", False, "594x420"):     2346,
    ("i1", False, "329x483"):  1440,
    ("i1", False, "483x329"):  1430,
    ("i1", False, "A3"):       1088,
    ("i1", False, "420x297"):  1081,
    ("i1", False, "11x17"):    1015,
    ("i1", False, "Legal"):     588,
    ("i1", False, "A4"):        483,
    ("i1", False, "A4R"):       480,
    ("i1", False, "Letter"):    441,
    ("i1", False, "LetterR"):   464,
    ("i1", False, "203x254"):   380,
    # 127x178 / 4x6 fit at margin=10 *with -P* (measured); they remain
    # infeasible only in the non-P M10 tables.
    ("i1", False, "127x178"):   120,
    ("i1", False, "4x6"):        70,
    ("i1", False, "10x15cm"):    70,
    ("i1", False, "postcard"):   70,
    # ---- i1Pro 3 Plus ---------------------------------------------
    ("p3", False, "A2"):        552,
    ("p3", False, "594x420"):      544,
    ("p3", False, "329x483"):   342,
    ("p3", False, "483x329"):   324,
    ("p3", False, "A3"):        256,
    ("p3", False, "420x297"):   230,
    ("p3", False, "11x17"):     224,
    ("p3", False, "Legal"):     130,
    ("p3", False, "A4"):        100,
    ("p3", False, "A4R"):        96,
    ("p3", False, "Letter"):    100,
    ("p3", False, "LetterR"):    98,
    ("p3", False, "203x254"):    80,
    # 127x178 / 4x6 omitted: infeasible at margin=10
}

_PER_SHEET_CAPACITY_A095_P: dict[tuple[str, bool, str], int] = {
    # ---- i1Pro / i1Pro 2 / i1Pro 3 --------------------------------
    ("i1", False, "A2"):       2809,
    ("i1", False, "594x420"):     2700,
    ("i1", False, "329x483"):  1722,
    ("i1", False, "483x329"):  1708,
    ("i1", False, "A3"):       1296,
    ("i1", False, "420x297"):  1325,
    ("i1", False, "11x17"):    1292,
    ("i1", False, "Legal"):     780,
    ("i1", False, "A4"):        625,
    ("i1", False, "A4R"):       576,
    ("i1", False, "Letter"):    598,
    ("i1", False, "LetterR"):   578,
    ("i1", False, "203x254"):   504,
    ("i1", False, "127x178"):   182,
    ("i1", False, "4x6"):       121,
    ("i1", False, "10x15cm"):   110,
    ("i1", False, "postcard"):  100,
    # ---- i1Pro 3 Plus ---------------------------------------------
    ("p3", False, "A2"):        650,
    ("p3", False, "594x420"):      629,
    ("p3", False, "329x483"):   400,
    ("p3", False, "483x329"):   390,
    ("p3", False, "A3"):        306,
    ("p3", False, "420x297"):   286,
    ("p3", False, "11x17"):     306,
    ("p3", False, "Legal"):     182,
    ("p3", False, "A4"):        132,
    ("p3", False, "A4R"):       126,
    ("p3", False, "Letter"):    130,
    ("p3", False, "LetterR"):   119,
    ("p3", False, "203x254"):   108,
    ("p3", False, "127x178"):    35,
    ("p3", False, "4x6"):        20,
    ("p3", False, "10x15cm"):    20,
    ("p3", False, "postcard"):   20,
}

_PER_SHEET_CAPACITY_A095_NO_LB_P: dict[tuple[str, bool, str], int] = {
    # ---- i1Pro / i1Pro 2 / i1Pro 3 --------------------------------
    ("i1", False, "A2"):       2650,
    ("i1", False, "594x420"):     2628,
    ("i1", False, "329x483"):  1596,
    ("i1", False, "483x329"):  1624,
    ("i1", False, "A3"):       1224,
    ("i1", False, "420x297"):  1250,
    ("i1", False, "11x17"):    1178,
    ("i1", False, "Legal"):     690,
    ("i1", False, "A4"):        550,
    ("i1", False, "A4R"):       544,
    ("i1", False, "Letter"):    529,
    ("i1", False, "LetterR"):   527,
    ("i1", False, "203x254"):   441,
    ("i1", False, "127x178"):   143,
    ("i1", False, "4x6"):        88,
    ("i1", False, "10x15cm"):    88,
    ("i1", False, "postcard"):   80,
    # ---- i1Pro 3 Plus ---------------------------------------------
    ("p3", False, "A2"):        625,
    ("p3", False, "594x420"):      612,
    ("p3", False, "329x483"):   380,
    ("p3", False, "483x329"):   377,
    ("p3", False, "A3"):        289,
    ("p3", False, "420x297"):   275,
    ("p3", False, "11x17"):     270,
    ("p3", False, "Legal"):     154,
    ("p3", False, "A4"):        121,
    ("p3", False, "A4R"):       119,
    ("p3", False, "Letter"):    110,
    ("p3", False, "LetterR"):   105,
    ("p3", False, "203x254"):    90,
    ("p3", False, "127x178"):    25,
    # ("p3", False, "4x6") omitted: infeasible at -a 0.95 -P
}

_PER_SHEET_CAPACITY_A095_M10_P: dict[tuple[str, bool, str], int] = {
    # ---- i1Pro / i1Pro 2 / i1Pro 3 --------------------------------
    ("i1", False, "A2"):       2703,
    ("i1", False, "594x420"):     2664,
    ("i1", False, "329x483"):  1680,
    ("i1", False, "483x329"):  1620,
    ("i1", False, "A3"):       1260,
    ("i1", False, "420x297"):  1224,
    ("i1", False, "11x17"):    1221,
    ("i1", False, "Legal"):     750,
    ("i1", False, "A4"):        576,
    ("i1", False, "A4R"):       560,
    ("i1", False, "Letter"):    575,
    ("i1", False, "LetterR"):   561,
    ("i1", False, "203x254"):   460,
    # 127x178 / 4x6 fit at margin=10 *with -P* (measured); they remain
    # infeasible only in the non-P M10 tables.
    ("i1", False, "127x178"):   169,
    ("i1", False, "4x6"):       100,
    ("i1", False, "10x15cm"):    90,
    ("i1", False, "postcard"):   90,
    # ---- i1Pro 3 Plus ---------------------------------------------
    ("p3", False, "A2"):        625,
    ("p3", False, "594x420"):      629,
    ("p3", False, "329x483"):   400,
    ("p3", False, "483x329"):   360,
    ("p3", False, "A3"):        289,
    ("p3", False, "420x297"):   275,
    ("p3", False, "11x17"):     272,
    ("p3", False, "Legal"):     168,
    ("p3", False, "A4"):        132,
    ("p3", False, "A4R"):       119,
    ("p3", False, "Letter"):    120,
    ("p3", False, "LetterR"):   112,
    ("p3", False, "203x254"):    99,
    # 127x178 / 4x6 omitted: infeasible at margin=10
}

_PER_SHEET_CAPACITY_A095_M10_NO_LB_P: dict[tuple[str, bool, str], int] = {
    # ---- i1Pro / i1Pro 2 / i1Pro 3 --------------------------------
    ("i1", False, "A2"):       2597,
    ("i1", False, "594x420"):     2592,
    ("i1", False, "329x483"):  1554,
    ("i1", False, "483x329"):  1566,
    ("i1", False, "A3"):       1188,
    ("i1", False, "420x297"):  1176,
    ("i1", False, "11x17"):    1147,
    ("i1", False, "Legal"):     690,
    ("i1", False, "A4"):        528,
    ("i1", False, "A4R"):       528,
    ("i1", False, "Letter"):    529,
    ("i1", False, "LetterR"):   527,
    ("i1", False, "203x254"):   420,
    # 127x178 / 4x6 fit at margin=10 *with -P* (measured); they remain
    # infeasible only in the non-P M10 tables.
    ("i1", False, "127x178"):   143,
    ("i1", False, "4x6"):        70,
    ("i1", False, "10x15cm"):    70,
    ("i1", False, "postcard"):   70,
    # ---- i1Pro 3 Plus ---------------------------------------------
    ("p3", False, "A2"):        600,
    ("p3", False, "594x420"):      612,
    ("p3", False, "329x483"):   360,
    ("p3", False, "483x329"):   348,
    ("p3", False, "A3"):        272,
    ("p3", False, "420x297"):   264,
    ("p3", False, "11x17"):     255,
    ("p3", False, "Legal"):     154,
    ("p3", False, "A4"):        121,
    ("p3", False, "A4R"):       112,
    ("p3", False, "Letter"):    110,
    ("p3", False, "LetterR"):   105,
    ("p3", False, "203x254"):    90,
    # 127x178 / 4x6 omitted: infeasible at margin=10
}


def query_patches(
    instrument: str,
    paper: str,
    double_density: bool = False,
    suppress_lb: bool = True,
    margin_mm: int = 6,
    patch_scale: float = 1.0,
    triple_density: bool = False,
    no_strip_limit: bool = False,
) -> int | None:
    """Return patches-per-sheet for the given combination, or None if unknown.

    suppress_lb=True  → values measured with -L (left-clip border suppressed, default).
    suppress_lb=False → values measured without -L (left-clip border present).
    margin_mm         → must be one of SUPPORTED_MARGINS, else returns None.
    patch_scale       → must be one of SUPPORTED_PATCH_SCALES, else returns None.
    triple_density    → ColorMunki-only synthetic mode (i1 layout). The table
                        was measured at -a 1.3 -m 5 -P (the i1Pro emulation
                        preset the UI seeds when the user enables Triple
                        density). When the caller has overridden any of those
                        layout knobs the table no longer applies — this
                        function returns None and the caller falls back to a
                        live binary search via _build_printtarg_args, which
                        honors the overrides.
    no_strip_limit    → i1/p3 only: printtarg -P removes the strip-length cap.
                        When True for i1/p3, the dedicated _P variant tables
                        are consulted. Ignored for CM (per-patch reader) and
                        SS (XY flatbed) — -P has no effect on their layouts.
    Callers fall back to a live binary search on a None result.
    """
    if triple_density and instrument == "CM":
        # Triple table was measured at the i1Pro emulation preset; any
        # override (manual mode lets the user edit -a / -m / -P after
        # toggling Triple density on) invalidates the lookup.
        if (abs(patch_scale - 1.3) > 0.01
                or margin_mm != 5
                or not no_strip_limit):
            return None
        db = _PER_SHEET_CAPACITY_TRIPLE if suppress_lb else _PER_SHEET_CAPACITY_TRIPLE_NO_LB
        return db.get(paper)

    # Normalise: -h is meaningful on CM (double density via rig) and on
    # SS (hexagon patches). Strip instruments (i1, p3) never use it.
    dd = double_density if instrument in {"CM", "SS"} else False
    # -P only changes the layout on strip instruments (i1, p3).
    nsl = no_strip_limit and instrument in {"i1", "p3"}

    if abs(patch_scale - 1.0) <= 0.01:
        if margin_mm == 6:
            if nsl:
                db = _PER_SHEET_CAPACITY_P if suppress_lb else _PER_SHEET_CAPACITY_NO_LB_P
            else:
                db = _PER_SHEET_CAPACITY if suppress_lb else _PER_SHEET_CAPACITY_NO_LB
        elif margin_mm == 10:
            if nsl:
                db = _PER_SHEET_CAPACITY_M10_P if suppress_lb else _PER_SHEET_CAPACITY_M10_NO_LB_P
            else:
                db = _PER_SHEET_CAPACITY_M10 if suppress_lb else _PER_SHEET_CAPACITY_M10_NO_LB
        else:
            return None
    elif abs(patch_scale - 0.95) <= 0.01:
        if margin_mm == 6:
            if nsl:
                db = _PER_SHEET_CAPACITY_A095_P if suppress_lb else _PER_SHEET_CAPACITY_A095_NO_LB_P
            else:
                db = _PER_SHEET_CAPACITY_A095 if suppress_lb else _PER_SHEET_CAPACITY_A095_NO_LB
        elif margin_mm == 10:
            if nsl:
                db = _PER_SHEET_CAPACITY_A095_M10_P if suppress_lb else _PER_SHEET_CAPACITY_A095_M10_NO_LB_P
            else:
                db = _PER_SHEET_CAPACITY_A095_M10 if suppress_lb else _PER_SHEET_CAPACITY_A095_M10_NO_LB
        else:
            return None
    else:
        return None

    return db.get((instrument, dd, paper))


def uses_default_layout(pt_params: dict) -> bool:
    """Return True when all printtarg layout params match the lookup baseline."""
    for key, default_val in LOOKUP_BASELINE.items():
        if pt_params.get(key, default_val) != default_val:
            return False
    return True


#: Words that identify each chart instrument family in the model string an
#: instrument reports when it is opened (#130, Knut 2026-07-29). Lower case;
#: a match on any word is a match on the family.
INSTRUMENT_MODEL_WORDS: dict[str, tuple[str, ...]] = {
    "i1": ("i1pro", "i1 pro", "eye-one", "eyeone"),
    "p3": ("i1pro3 plus", "i1pro 3 plus", "i1 pro 3 plus"),
    "CM": ("colormunki", "color munki", "i1studio", "i1 studio",
           "colorchecker studio"),
    "SS": ("spectroscan",),
    # The CR30 reports itself over USB/BLE; "chnspec" is the vendor name that
    # also appears in some firmware strings (#159).
    "CR30": ("cr30", "chnspec"),
    "isis": ("i1isis", "isis"),
}


def instrument_family_of(model: str) -> "str | None":
    """Which chart-instrument family a reported model belongs to, or None.

    ``model`` is what the instrument itself says when it is opened — e.g.
    "X-Rite ColorMunki". Returns the chart code ("CM", "i1", …) so a chart's
    instrument and the connected device can be compared.

    The i1Pro 3 Plus is checked before the plain i1Pro family, because its
    model string contains "i1Pro" as well and the more specific answer is the
    right one.
    """
    text = (model or "").strip().lower()
    if not text:
        return None
    # NOTE: this tuple is hand-maintained and is NOT derived from
    # INSTRUMENT_MODEL_WORDS - a family added to the dict but missed here is
    # silently never matched, and instrument_mismatch() below goes blind for it.
    for code in ("p3", "CM", "SS", "CR30", "isis", "i1"):
        if any(word in text for word in INSTRUMENT_MODEL_WORDS[code]):
            return code
    return None


def instrument_mismatch(chart_code: str, model: str) -> "tuple[str, str] | None":
    """``(chart_label, connected_label)`` when the connected instrument is not
    the one the chart was laid out for, else None.

    Silent when the model cannot be recognised: an unknown device is not
    evidence of a mismatch, and a wrong warning would be worse than none.
    """
    found = instrument_family_of(model)
    if not chart_code or found is None or found == chart_code:
        return None
    # The i1Pro family and the 3 Plus lay out differently, but a chart made for
    # the plain family can still be read by a 3 Plus — the patches are only
    # larger than it needs. Everything else is a genuine mismatch.
    if chart_code == "i1" and found == "p3":
        return None
    return (INSTRUMENT_LABELS.get(chart_code)
            or _FAMILY_LABELS.get(chart_code, chart_code),
            INSTRUMENT_LABELS.get(found) or _FAMILY_LABELS.get(found, found))
