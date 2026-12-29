"""Tests for LayoutRecipe + PresetStore (round-trip persistence, presets)."""
import pytest

from workflow.layout_engine.presets import (
    LayoutRecipe, PresetStore, default_recipe,
)


def test_mode_and_preset_key():
    assert LayoutRecipe(instrument="i1", clip_border=True).mode() == "clip"
    assert LayoutRecipe(instrument="i1", clip_border=False).mode() == "noclip"
    # ColorMunki: normal + two high-density levels
    assert LayoutRecipe(instrument="CM", cm_density=1).mode() == "freehand"
    assert LayoutRecipe(instrument="CM", cm_density=2).mode() == "high"
    assert LayoutRecipe(instrument="CM", cm_density=3).mode() == "extrahigh"
    assert LayoutRecipe(instrument="SS", hflag=True).mode() == "hex"
    assert LayoutRecipe(instrument="41").mode() == "default"
    assert LayoutRecipe(instrument="i1", paper="A4", clip_border=True).preset_key() == "i1|A4|clip"


def test_recipe_dict_roundtrip():
    r = LayoutRecipe(instrument="CM", paper="A3", hflag=True, seed=123, pscale=0.9)
    r2 = LayoutRecipe.from_dict(r.to_dict())
    assert r2 == r
    # unknown keys ignored (forward-compat)
    r3 = LayoutRecipe.from_dict({**r.to_dict(), "future_field": 1})
    assert r3 == r


def test_build_kwargs_maps_clip_border():
    assert LayoutRecipe(instrument="i1", clip_border=False).build_kwargs()["nolpcbord"] is True
    assert LayoutRecipe(instrument="i1", clip_border=True).build_kwargs()["nolpcbord"] is False
    # clip_border irrelevant for non-i1 -> never suppresses
    assert LayoutRecipe(instrument="CM", clip_border=False).build_kwargs()["nolpcbord"] is False


def test_store_get_set_default_fallback():
    store = PresetStore()
    # nothing stored -> default
    d = store.get("i1", "A4", "clip")
    assert isinstance(d, LayoutRecipe) and d.instrument == "i1" and d.clip_border is True
    # set then get returns stored values (seed dropped from presets)
    store.set(LayoutRecipe(instrument="i1", paper="A4", clip_border=True, pscale=0.8, seed=99))
    got = store.get("i1", "A4", "clip")
    assert got.pscale == 0.8
    assert got.seed is None


@pytest.mark.parametrize("instrument", ["i1", "FD9"])
def test_all_fields_persist_through_named_dict(instrument):
    """Every engine option must survive the file-backed preset path
    (store.set → as_named_dict → from_named_dict → get) so it saves as a default
    / preset like the printtarg options. Presets drop only the per-chart seed."""
    from dataclasses import fields, replace
    full = LayoutRecipe(
        instrument=instrument, paper="A4", clip_border=True, dpi=150, randomize=True,
        cm_density=1, spacer_on=True, spacer_mode="bw",
        spacer_palette=["#112233", "#445566"], pscale=0.9, sscale=1.1,
        border=8.0, margin_top=10.0, margin_right=8.0, margin_bottom=12.0,
        margin_left=9.0, patch_w_mm=9.0, patch_h_mm=11.0, spacer_width_mm=2.0,
        fd9_gap_mm=0.0 if instrument == "FD9" else 1.0,
        inter_patch_mm=1.0, max_strip_mm=200.0, strip_indicator_gap_mm=3.0,
        offset_x_mm=4.0, offset_y_mm=5.0, bit16=True, compression="zlib",
        show_strip_indicators=True, show_row_indicators=False,
        label_style_explicit=True,
        layout_explicit=True, margins_explicit=True, align_explicit=True,
        indicator_font="Inter", indicator_size_mm=4.0,
        indicator_bold=True, indicator_italic=True, underline_mode="cycle",
        underline_thickness_mm=0.8, underline_gap_mm=1.2, chart_text="{project}",
        chart_text_font="Inter", chart_text_size_mm=3.5, chart_text_bold=True,
        chart_text_italic=True, chart_text_align="between_margins",
        stamp_command=True, clip_border_width_mm=30.0,
        edge_frame="measured", centre_cross=True,
        clip_content_mode="text", clip_content_when_on="image", clip_text="ID", clip_text_font="Inter",
        clip_image_path="/tmp/logo.png", nolimit=True, strip_pattern="A-Z",
        patch_pattern="0-9,@-9;1-99",
        # EVERY field has to be set to a NON-DEFAULT value, or the loop below
        # compares a default against a default and passes whether the field
        # travelled or not. The ruler-marker fields were all left at their
        # defaults here, so this test would not have noticed one being dropped —
        # found while adding the two edge switches (#164).
        helper_markers=True, helper_marker_edge_mm=3.5,
        helper_marker_len_mm=5.5, helper_marker_per_patch=6,
        helper_markers_top_bottom=False, helper_markers_sides=False,
        clip_image_rotation=90, clip_image_scale=140.0,
        clip_image_offset_x_mm=2.5, clip_image_offset_y_mm=-3.5,
        clip_flip_180=True, clip_side="right", clip_text_size_mm=4.5,
        clip_text_align="top", clip_text_rule=1,
        clip_border_free_space=False, row_indicator_rotation=90,
        avoid_dark_light_neighbours=True,
        text_edge_mm=5.0, text_edge_top_mm=6.0, text_edge_clip_mm=7.0,
        strip_label_offset_mm=-1.5, strip_label_offset_x_mm=2.5,
        indicator_rotation=90,
        indicator_align="center", edge_spacers=True,
        patch_area_align="center-right", cm_stagger=True, export_pdf=True,
        hex_flat_top=True,
        strip_label_side="left",
        hflag=True, use_instrument_margins=False, layout_mode="patch_first",
        area_method="by_grid", area_cols=12, area_rows=18, area_ratio=1.25,
        area_min_patch_mm=6.0, strip_gap_mm=2.5,
        # the page-output Beta's two fields (#215): a store keeps them as
        # they are, whatever the Beta's state
        page_size={"w": [4096, "px"], "h": [2730, "px"], "ppi": 2731},
        tiff_res_unit="in")
    store = PresetStore()
    store.set(full)
    reloaded = PresetStore.from_named_dict(store.as_named_dict())
    got = reloaded.get(instrument, "A4", full.mode())
    # every field except the deliberately-dropped per-chart seed must match
    for f in fields(LayoutRecipe):
        if f.name == "seed":
            assert got.seed is None
            continue
        if f.name == "seed_fixed":
            # Dropped with the seed, and for the same reason: a stored ON with
            # no number beside it would tick "Use a fixed seed" over whatever
            # the Seed box happened to be holding.
            assert got.seed_fixed is None
            continue
        assert getattr(got, f.name) == getattr(full, f.name), f.name


def test_the_full_recipe_really_is_full():
    """The round-trip test above is only as good as its sample: a field left at
    its default compares equal whether it survived the trip or not. So the
    sample must differ from a fresh recipe in EVERY field it can.

    Kept honest by naming the exceptions out loud rather than by trusting that
    somebody remembered to extend the literal.
    """
    from dataclasses import fields
    import inspect

    src = inspect.getsource(test_all_fields_persist_through_named_dict)
    default = LayoutRecipe()
    # Fields that legitimately cannot be varied here.
    skip = {
        "seed",                 # deliberately dropped by a preset
        "seed_fixed",           # dropped with it (PresetStore.set)
        "instrument", "paper",  # the preset KEY — varying them changes the slot
        "clip_border",          # ditto: part of the mode in the key
        "spacer_overrides",     # per-chart click state, not a preset value
        # FD-9 recipes only (the sample is an i1Pro's, and the instrument is
        # the key); its own round trip: tests/test_fd9_4325_panel.py.
        "fd9_clip_border",
        # i1iO recipes only (written only for an "IO2" recipe, and the sample
        # is an i1Pro's); their round trips: tests/test_i1io_aiming_crosses_ui
        # .py and tests/test_i1io_layout_options.py; the clip border's in
        # tests/test_i1io_clip_border.py.
        "i1io_crosses", "i1io_align", "i1io_clip_border", "i1io_text_bold",
        "i1io_numbers_edge_mm", "i1io_text_align", "i1io_limits",
        "i1io_pieces",
        # ...and the i1iO redesign's two markers (written only for an "IO2"
        # recipe): tests/test_i1io_old_save_conversion.py.
        "i1io_field_frame", "i1io_rules",
        # ...and the i1iO's own "Use instrument margins" tick (2026-12-01): round
        # trips in tests/test_i1io_instrument_limits.py
        "i1io_instr_margins",
        # ...and which i1iO margin boxes a person typed into (P7, 2026-12-05):
        # tests/test_knut_4391_i1io_fixes.py
        "i1io_margins_typed",
        # ...and the page number of an i1iO chart begun from 4.3.93 on (Q3, N3)
        "i1io_page_number",
        # ...and the fitted patch numbers of one begun from 4.3.95 on
        "i1io_number_fit",
        # ...and an i1iO chart laid out on i1Profiler's grid (4.3.116, written
        # only for an "IO2" recipe): tests/test_4416_i1io_i1profiler_grid.py
        "i1io_i1profiler_grid",
        # ...and why one it was asked for keeps ChromIQ's layout (4.3.116,
        # review 2): tests/test_4416_i1io_grid_review.py
        "i1io_i1profiler_grid_refused",
        # ...and a Guided CR30 / SpectroScan chart begun from 4.3.96 on keeps
        # its letters off the patches (written only for "CR30" / "SS"):
        # tests/test_guided_strip_letters_never_touch_a_patch.py
        "letters_clear_patches",
        # ...and the mark of a chart for the printer's black and white mode (a
        # Beta, 4.3.138), set by its preset: tests/test_bw_mode_charts.py
        "bw_mode",
        # ...and how long "auto" lets the strips of an i1Pro 3 Plus chart
        # begun from 4.3.131 on become (written only for a "p3" recipe):
        # tests/test_the_i1pro3plus_strips_use_the_long_ruler.py
        "auto_strip_mm",
        # ...and the i1iO's patch shape and its turn (item 80d; written only for
        # an "IO2" recipe): tests/test_i1io_every_option_persists.py.
        "i1io_hex", "i1io_hex_turned",
        # i1iSis recipes only (written only for an "XRISIS" recipe, and the
        # sample is an i1Pro's); their round trip through all four places:
        # tests/test_isis_every_option_persists.py.
        "isis_model", "isis_header_mm", "isis_tight", "isis_barcode",
        "isis_trailer_mm", "isis_arrows", "isis_outline",
        "isis_corner_labels", "isis_strip_letters",
        "isis_notes_band", "isis_notes_place", "isis_notes_height_mm",
        "isis_align",
        # ...and the division of a stored i1iSis chart, which only the chart's
        # own record holds (never a preset): tests/test_isis_pieces_record.py
        "isis_pieces",
        # Barbieri recipes only (written only for a "B100XY" recipe, and the
        # sample is an i1Pro's); their round trip through all four places:
        # tests/test_barbieri_every_option_persists.py.
        "barbieri_head", "barbieri_check_patches", "barbieri_marks",
        "barbieri_size",
    }
    missing = [f.name for f in fields(LayoutRecipe)
               if f.name not in skip and f"{f.name}=" not in src]
    assert not missing, (
        "these recipe fields are never set in the round-trip sample, so a "
        f"dropped one would pass unnoticed: {missing}")


def test_from_channels_json(tmp_path):
    import json
    rec = LayoutRecipe(instrument="i1", paper="A4", clip_border=True,
                       clip_content_mode="branding", underline_mode="cycle",
                       indicator_bold=True)
    ch = tmp_path / "c.channels.json"
    ch.write_text(json.dumps({"layout": {"engine": "chromiq", "seed": 42,
                                         "recipe": rec.to_dict()}}), encoding="utf-8")
    got = LayoutRecipe.from_channels_json(ch)
    assert got is not None
    assert got.clip_content_mode == "branding"
    assert got.underline_mode == "cycle"
    assert got.indicator_bold is True
    assert got.seed == 42                    # build seed carried for reproduction
    # not an engine chart → None
    nb = tmp_path / "nb.channels.json"
    nb.write_text(json.dumps({"layout": {"strips": []}}), encoding="utf-8")
    assert LayoutRecipe.from_channels_json(nb) is None
    assert LayoutRecipe.from_channels_json(tmp_path / "missing.json") is None


def test_store_save_load(tmp_path):
    store = PresetStore.factory_defaults()
    p = tmp_path / "presets.json"
    store.save(p)
    loaded = PresetStore.load(p)
    assert loaded.keys() == store.keys()
    assert "i1|A4|clip" in loaded.keys()
    assert "CM|A4|high" in loaded.keys()


def test_factory_defaults_have_modes():
    f = PresetStore.factory_defaults()
    keys = f.keys()
    assert "i1|A4|noclip" in keys
    assert "SS|A4|hex" in keys
    # ColorMunki gets normal + two high-density presets per paper
    assert "CM|A4|freehand" in keys
    assert "CM|A4|high" in keys
    assert "CM|A4|extrahigh" in keys


def test_default_recipe_mode_application():
    assert default_recipe("i1", "A4", mode="noclip").clip_border is False
    assert default_recipe("CM", "A4", mode="high").cm_density == 2
    assert default_recipe("CM", "A4", mode="extrahigh").cm_density == 3


def test_spectroscan_defaults_to_patch_first():
    """A flatbed reads a fixed grid, so the SpectroScan defaults to patch-first
    (area-first + By-minimum-width collapses it to full-width bands). Other
    instruments keep the generic area-first default."""
    assert default_recipe("SS", "A4").layout_mode == "patch_first"
    assert default_recipe("SS", "A4", mode="hex").layout_mode == "patch_first"
    assert default_recipe("SS", "A4", mode="flat").layout_mode == "patch_first"
    assert default_recipe("i1", "A4").layout_mode == "area_first"
    assert default_recipe("CM", "A4").layout_mode == "area_first"


def test_from_build_kwargs_roundtrip_and_detection():
    """A chart whose channels.json stored build-kwargs (not a recipe) must
    reload faithfully — esp. clip_border (kwargs spell it nolpcbord) (#93)."""
    # "Prioritise patch size", where the patch scale reaches the engine; in the
    # dataclass default, area-first, it is hidden and sent as 1.0 (B8-1540).
    r = LayoutRecipe(instrument="i1", paper="A4", clip_border=False, border=10.0,
                     layout_mode="patch_first",
                     pscale=0.95, underline_mode="cycle", cm_density=1,
                     indicator_rotation=90)
    kw = r.build_kwargs()
    assert kw["nolpcbord"] is True              # no-clip → nolpcbord True
    # from_dict auto-detects the kwargs shape and maps it back
    back = LayoutRecipe.from_dict(kw)
    assert back.clip_border is False            # not silently defaulted to True
    assert back.border == 10.0
    assert back.pscale == 0.95
    assert back.underline_mode == "cycle"
    assert back.indicator_rotation == 90
    # a real recipe dict still loads as before (not misdetected)
    assert LayoutRecipe.from_dict(r.to_dict()).clip_border is False
