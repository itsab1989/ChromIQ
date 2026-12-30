"""Persistent application settings via QSettings."""
from __future__ import annotations

from typing import Any

from PyQt6.QtCore import QSettings

from core.logger import get_logger
from core.platform_paths import default_argyll_bin_dir, is_macos, is_windows

log = get_logger(__name__)

from core.beta_registry import LOGGED_KEYS as _LOGGED_OPTION_KEYS  # noqa: E402
from core.beta_registry import show as _beta_show  # noqa: E402

#: 4.3.50: settings whose VALUE never goes into the app log (a device's serial
#: or id, a Bluetooth address, a salt): one list, in core.log_privacy, which also
#: hides such a value in an older line. ``settings.set`` logs the key only.
from core.log_privacy import UNLOGGED_SETTING_KEYS as UNLOGGED_VALUE_KEYS  # noqa: E402
from core.i1pro2_lights_quiet import DEFAULT_S as _LIGHTS_QUIET_DEFAULT_S  # noqa: E402
from core import instrument_waits as _WAITS  # noqa: E402  (4.3.53)

#: S5 (4.3.50): the app log's per-install salt (``core.log_privacy``)
LOG_PRIVACY_SALT_KEY = "log_privacy_salt"


def log_privacy_salt() -> str:
    """The log filter's random salt, made and stored the first time. Read and
    written through QSettings directly, NOT through :class:`AppSettings`, whose
    own log lines would ask for this very salt. Honours the sandbox
    (``CHROMIQ_SETTINGS_FILE``) as :class:`AppSettings` does. "" on failure."""
    import os
    import secrets
    try:
        sandbox = os.environ.get(SETTINGS_FILE_ENV, "").strip()
        if sandbox:
            from PyQt6.QtCore import QSettings as _QtSettings
            qs = QSettings(sandbox, _QtSettings.Format.IniFormat)
        else:
            qs = QSettings("ChromIQ", "ChromIQ")
        v = str(qs.value(LOG_PRIVACY_SALT_KEY, "") or "")
        if len(v) < 16:
            qs.setValue(LOG_PRIVACY_SALT_KEY, secrets.token_hex(16))
            qs.sync()
            # read back what the file holds: a second process starting at the
            # same moment may have written its own first; both then use one
            v = str(qs.value(LOG_PRIVACY_SALT_KEY, "") or "")
        return v
    except Exception:      # noqa: BLE001
        return ""

DEFAULTS: dict[str, Any] = {
    # ArgyllCMS
    "argyll_bin_path":           default_argyll_bin_dir(),
    "custom_output_path":        "",       # "" = ~/ChromIQ/
    # Step 1 — chart creation
    "chart_mode":                "guided",
    "chart_instrument":          "i1",
    # What "Save as Defaults" stored with the i1Pro 3 Plus: how long a strip
    # Guided may make it (`LayoutRecipe.auto_strip_mm`); 0 = saved before
    # 4.3.131, 220 mm.
    "chart_auto_strip_mm":       0.0,
    # Which reader Tools ▸ "Read single patches" uses: "auto", "argyll" or
    # "cr30". A NEW key, defaulting to the behaviour that already ran, so
    # nothing moves for anybody and there is no migration to write. "auto"
    # recognises a CR30 this machine has already reached over USB and
    # otherwise starts ArgyllCMS spotread exactly as before.
    "spot_read_instrument":      "auto",
    "chart_paper":               "A4",
    "chart_fd9_patch_mm":        8.0,
    "chart_fd9_patch_h_mm":      0.0,
    "chart_fd9_gap_mm":          1.0,
    "chart_fd9_strip_gap_mm":    1.0,
    "chart_pages":               1,
    # Charts whose page pictures were looked at (`ui.old_pages_check`), as a
    # JSON object {content key: "fine" or "left"}. Never a chart's name.
    "old_pages_checked":         "",
    # Which BUILT-IN presets the Create Chart lists show directly (Knut, #182
    # 5818659478), as a JSON object {preset key: shown}. It holds only the
    # person's OWN decisions from the window behind the gear button; "" means
    # "the shipped list" (data/preset_defaults.json). See
    # core/curated_presets.py for why a copy of the defaults is never stored.
    "builtin_presets_shown":     "",
    # The gear window's "Filter preset-dropdown list according to selected
    # paper size" (Knut, #182 5832303551): True lists only the BUILT-IN
    # presets on the paper Create Chart has selected (core/curated_presets.py).
    # OFF by default since beta 47 (Knut, #182 5860041950: "The 'Filter
    # preset-dropdown list...' in the 'Settings for built-in presets' window
    # shall be OFF by default"; it was ON since 5833232475). No migration: the
    # window stores the box only when it CHANGES it, so a stored value is
    # always a person's own choice and is kept.
    "builtin_presets_paper_filter": False,
    "chart_double_density":      False,
    "chart_disable_left_border": False,
    # Print info into the i1Pro left clip strip (auto-applies in guided when
    # gating holds: instrument i1/p3, -L off, paper >= A4/Letter).
    "chart_left_clip_info":      False,
    "targen_device_type":        "2",      # Print RGB
    "targen_patches":            0,        # 0 = auto-computed
    # Neutral-patch anchor: the total patch count at which a chart gets the
    # standard 32 grey / 4 white / 4 black. Neutral counts scale relative to
    # this in both Guided and Manual mode (lower = denser, higher = sparser).
    # Default 560 = the i1Pro+A4-landscape reference layout; see
    # workflow.chart_creator.REF_BUDGET. Floors/caps still apply.
    "grey_ramp_reference":       560,
    "targen_good_mode":          True,
    "targen_extra_args":         "",
    "printtarg_dpi":             300,
    "printtarg_extra_args":      "",
    # i1Pro chart layout default: combined -m/-M margin + -a patch scale preset.
    # Applied when instrument == "i1" in both guided and manual modes. Other
    # instruments (p3, CM, SS) are unaffected and keep their existing defaults.
    # See data/patch_db.I1PRO_DEFAULT_PRESETS for the available preset keys.
    "i1pro_default_preset":      "m10_a0.95",
    # Custom ChromIQ chart-layout engine (issue #93). When True, charts are
    # generated by workflow/layout_engine instead of ArgyllCMS printtarg.
    # This toggle governs the MANUAL tab — default ON since 4.0.0 (Knut,
    # 2026-08-13: the engine "is better than printtarg, and deserves to be
    # the default"; schema 18 migrates users pinned to the old False by a
    # Settings→Save). printtarg stays one untick away, incl. the
    # printtarg-based built-in presets, which set their own layout. GUIDED
    # mode always uses the engine: it reproduces printtarg's Guided geometry
    # for every instrument/paper/option (verified 161/161, see the parity
    # matrix) — see _should_use_engine. Affects chart *generation* only,
    # never measurement.
    "use_chromiq_layout_engine": True,
    # Layout-engine presets (issue #93) are stored as user-browsable .json files
    # under presets_dir()/"Chart Layout" via core.preset_store — like the manual
    # tab presets — not in QSettings, so they can be shared/backed up externally.
    # When True, on i1Pro / i1Pro 3+ charts at paper >= A4/Letter:
    #   • Force printtarg -L (no native clip strip).
    #   • Post-process the TIFF to shift patches right by ~28 mm, creating a
    #     fresh white strip on the left.
    #   • Always stamp ChromIQ left-clip content (spectrum bar + 3 text columns)
    #     into that strip.
    #   • Skip the right-margin command/notes stamp (its area is now off-page).
    # Outside those conditions the setting has no effect.
    "i1pro_chromiq_clip_style":  False,
    # Auto-update the Create-Chart preview when a layout setting changes (only
    # once a chart has been generated/loaded). Re-lays-out the existing patch set
    # so it's fast (no targen), and suppresses the "room left on the last page"
    # pop-up while on. Default off (opt-in).
    "auto_update_preview":       False,
    # Step 2 — print
    "last_printer":              "",
    "print_input_slot":          "",
    "print_media":               "",
    "print_media_type":          "",
    "print_quality":             "",
    # Default to the OS print dialog on macOS *and* Windows.  The macOS native
    # path now reliably disables colour management for every driver — including
    # Canon, which previously colour-managed the chart regardless — by
    # replicating ColorByte Print-Tool's recipe: it declares the printer's own
    # device profile as the *application* output intent (identity transform =
    # true passthrough) and sets AP_ApplicationColorMatching on the session, in
    # addition to the driver's own no-colour key (e.g. Canon CNIJIntent2=1001).
    # See workflow/native_print_macos.py.  macOS users can still opt back to
    # ChromIQ's lp path in Settings. Windows has the same switch since #205
    # (4.3.8): off sends a PostScript printer ChromIQ's own PostScript raw
    # through the spooler (workflow/win_raw_printer.py); the dialog stays the
    # default there too. Until then get() forced it on, because Windows had no
    # route of ChromIQ's own.
    "use_native_print_dialog":   is_windows() or is_macos(),
    # The printer the system print dialog last printed to (4.3.24). With the
    # system dialog on, the edge note (M-EDGE-NOT-PRINTED) is about THIS
    # printer, never the hidden direct-print list, which can name a queue
    # that is not in use (lessbones, #214). "" = none yet: no note.
    "printer_last_used_by_dialog":     "",
    # How many times "Use default macOS printer dialog" has been switched
    # (Knut, #182, 2026-10-13: when that setting changes, the project must
    # ask again how a PostScript printer gets the chart). A project keeps the
    # count it was asked at beside its choice (``print_settings``
    # "postscript_dialog_changes"); a choice from an older count is asked
    # again at the next print through the dialog (``tab_print._ps_project_form``).
    "print_dialog_setting_changes": 0,
    "confirm_before_printing":   True,
    # ChromIQ lp pipeline only (macOS): when CUPS rejects PostScript (every
    # non-PostScript printer — Apple's CUPS ships no PS→raster chain), retry
    # with a ChromIQ-generated exact-size PDF instead of the raw TIFF; a Canon
    # or Epson's paper-profile job (which never tries PostScript) goes as that
    # PDF straight away. The raw-TIFF route hands placement to Apple's
    # cgimagetopdf, which shrinks a full-page chart to the imageable area and
    # ignores every ppi/scaling option (measured beta 16: PRO-300 A4 at 98.5 %
    # on "Printer Default" and 96.8 % on "A4", PictureMate 4x6 at 95 %); the
    # PDF places the chart 1:1 (overhang clips at the hardware margins, like
    # ColorSync Utility) and stays colour-passthrough (untagged device RGB on
    # the generic route, the paper profile on the vendor route; pixel-identical
    # colours measured against the TIFF).
    # ON by default since beta 16 (Basti, 2026-10-09); schema 28 moves users
    # who carried the old OFF (_migrate_pdf_print_fallback_default).
    # It matters ONLY on the lp route, i.e. while "Use default macOS printer
    # dialog" (use_native_print_dialog, above) is off. The dialog stays the
    # default route on macOS; this key never changes that, and Settings greys
    # the box out while the dialog is on.
    "pdf_print_fallback":        True,
    # 4.3.45: "Don't show this again" on the Windows confirmation to switch
    # the printer driver's colour management off before the print dialog
    # opens for a chart (M-PRINT-WIN-DRIVER-CM). Windows only; global.
    "print_win_hide_driver_cm_confirm": False,
    # "Warn me if a strip looks misaligned" (the chart-reading engine's
    # --safenet, #50). ON by default since 4.3.5 beta 8 (Basti, #210): it
    # had been off since it was added, and blind on real prints until #210
    # widened its fit bar. A Preferences setting, so global (per_target_
    # settings.md §1.1); schema 30 moves users who carried the old OFF
    # (_migrate_safenet_default).
    "misalign_safenet":          True,
    # Step 3 — measure
    "measure_disable_bidir":       True,
    # Suppresses the "forcing bidirectional on a non-randomised chart" warning
    # dialog once the user ticks "Don't show this again".
    "measure_hide_nonrandom_bidir_warning": False,
    # How many lines of its own text every log panel shows. Knut asked for 9
    # (beta.120: "only 6 lines of text are visible, but showing 9 is better");
    # it is a setting rather than a constant now because Basti asked for the
    # panels to be draggable, remembered, shared by every tab, and reset by
    # Restore Factory Defaults — all four of which fall out of one shared key.
    "log_visible_lines":           9,
    "measure_suppress_warnings":   True,
    # 4.3.129: the wrong strip question has its own switch, on by default (it was part of
    # the one above, and so off for nearly everybody)
    "measure_wrong_strip_check":   True,
    "measure_extra_args":          "",
    # -T IS ON BY DEFAULT, AT 0.7.
    #
    # chartread's -T multiplies the instrument's patch consistency threshold:
    # the driver takes many readings across one patch and rejects the strip when
    # they disagree by more than that (`(maxavg - minavg)/norm > PATCH_CONS_THR`,
    # i1pro_imp.c:6596; the constant is 0.1 on the i1Pro, 0.05 on the ColorMunki).
    # So it measures how EVEN a printed patch is — which is a print-quality
    # signal, not an obstacle: an uneven patch means a clogging nozzle, low ink
    # or a banding toner roller, and catching that while measuring is far
    # cheaper than finding it in a finished profile.
    #
    # beta.140 switched this off after reading a high misread count in Knut's
    # logs as evidence. That reading was wrong: those failures were deliberately
    # provoked for bug-fixing. He asked for the default back, and he is right:
    # 0.7 is a tested value that still catches real problems. NOTE THE
    # DIRECTION: the ratio SCALES the instrument's own limit, so 0.7 is
    # STRICTER than Argyll's default (0.07 on the i1Pro, 0.035 on the
    # ColorMunki; i1pro_imp.c:189, :7379), and values above 1 loosen it
    # (chartread.html, -T). An earlier version of this comment said 0.7
    # "accepts quite large variation", which had it backwards (challenge of
    # 2026-10-02, #182).
    "measure_tolerance_enabled":           True,
    "measure_tolerance_value":             0.7,
    "manual2_chartread_tolerance_enabled": True,
    # TI2 layout editor — randomised tagging. Well-mixed charts are tagged
    # automatically on save; this remembers whether to FORCE the tag on a
    # layout the safety check considers structured, and whether the user has
    # dismissed the force-risk warning.
    "ti2_editor_force_tag":              False,
    "ti2_editor_force_tag_hide_warning": False,
    # Step 4 — profile
    "colprof_algorithm":         "l",
    "colprof_quality":           "m",
    "colprof_extra_args":        "",
    # Step 5 — check & refine
    "profcheck_de_formula":      "k",       # "" / "-c" / "-k"
    "profcheck_intent":          "a",       # "a" = absolute,  "r" = relative
    "profcheck_sort":            True,
    "profcheck_verbosity":       "2",       # "1" = summary,  "2" = per-patch
    "profcheck_fwa_enabled":     False,
    "profcheck_fwa_illum":       "D50",
    "profcheck_illum":           "D50",
    "profcheck_observer":        "1931_2",
    "profcheck_prune_enabled":      False,
    "profcheck_prune_value":        3.0,
    "profcheck_x3dom":              False,
    "profcheck_refine_threshold":   2.0,
    # Step 5 — gamut viewer (iccgamut)
    "gamut_intent":              "a",     # a=absolute, r=relative, p=perceptual, s=saturation
    "gamut_pcs":                 "l",     # l=Lab, j=CIECAM02 Jab
    "gamut_sres":                20.0,    # surface resolution
    "gamut_axes":                True,    # show axes + white/black point
    "gamut_cusps":               False,   # cusp markers
    "gamut_edges":               False,   # edge plot
    "gamut_function":            "f",     # f=forward, b=backward
    "gamut_themed_colors":       True,   # remap vertex colors to app palette
    # Hide the log panel on every tab (Basti, 2026-08-07). Off by default:
    # the log is where a failure explains itself, so it is opt-out.
    "hide_log_output":           False,
    # Show the ArgyllCMS command boxes (Create Chart's and Build Profile's).
    # On by default: the boxes were always there on Create Chart, and the
    # Build Profile ones were asked for (dpreview, 2026-11-02). App-wide, not
    # per target (docs/design/per_target_settings.md: an app preference).
    "show_argyll_commands":      True,
    # Calibration workflow
    "calibration_mode":          False,
    "printcal_smoothing":        1.0,
    "printcal_verbosity":        1,
    "printcal_mode":             "initial",
    "applycal_mode":             "apply",
    # ChromIQ-style refinement: merge a pre-conditioning profile's measurement
    # data into the freshly measured chart before building (see workflow/ti3_merge.py)
    "chromiq_refinement":        False,
    # The new profile engine (Preferences > Beta), ONE switch, off by default.
    # Off = stock colprof exactly as before. On = the engine's Maximum
    # accuracy build. The Fast / Bit-exact / Maximum accuracy picker
    # ("gammap_mode") is gone since schema 32; see
    # `_migrate_engine_single_switch`.
    "profile_engine_beta":       False,
    # "Darkest black" stood beside the switch until schema 33. It is a Build
    # Profile row now, per target ("manual2_colprof_black_depth" is its saved
    # default); see `_migrate_black_depth_to_build_profile`.
    # The comparison option directly under the switch (2026-11-11, Basti):
    # after an engine build, colprof builds its own profile from the same
    # measurement and it is kept as `Run.colprof_comparison_icc`. On by
    # default; only read while the switch is on (greyed out while it is off).
    "profile_engine_colprof_comparison": True,
    # Chart-reading engine for the Measure tab (#126): "chromiq" = the bundled
    # chromiq-chartread fork (JSON protocol, per-strip autosave, direct strip
    # jumps, live patch feedback) — the default from v3.14.0; "argyll" = stock
    # chartread over a PTY (the classic path). Falls back to "argyll" at runtime
    # when the helper binary isn't present.
    "chartread_engine":          "chromiq",
    # Opt-in (Settings → Beta, "Also read the SpectroScan with the engine"): let the ChromIQ engine also drive XY tables
    # (GretagMacbeth SpectroScan) and autonomous chart readers (X-Rite i1iSis,
    # DTP70). Off by default → those modes route through stock chartread, which
    # is the proven path for them. Not yet verified on that hardware, so it's
    # opt-in for the adventurous (and for us to test). See --xychart.
    "engine_all_modes":          False,
    #: A "Calibrate" button beside Stop on the Measure tab, for a calibration
    #: between strips or patches (Knut #182 5965478577, Basti 5965500670).
    #: Off by default: the K key does the same at any time, and the button row
    #: is crowded in some languages. ChromIQ engine only.
    "measure_calibrate_button":  False,
    #: Let the scanner / camera tools accept a SpectroScan hexagonal chart.
    #: Off = the long-proven behaviour, which refuses them. The chart itself
    #: profiles correctly — measured end to end — but scanin's chart FINDER can
    #: abort the read on a honeycomb even when the four corners are given, and
    #: above a Sample area of ~64 % the sampling box escapes the hexagon and
    #: reads its neighbours. Until both are solved this stays opt-in.
    "scanner_hex_charts":        False,
    #: The scanner / camera window can also write a DCP camera profile
    #: (workflow/dcp_profile.py, #223), with the camera profiles Beta below.
    #: 4.3.108 (Basti, 2026-12-14): THE ONE CAMERA BETA, "Camera profiles"
    #: (Preferences > Beta, `workflow.camera_beta`). It replaces the three
    #: switches "dcp_profiles_beta" (DCP camera profiles, 2026-12-11),
    #: "camera_frame_beta" (the frame for camera photos, #223) and
    #: "camera_printer_beta" (a printer profile measured with a camera,
    #: 4.3.107), which are no defaults any more: the schema 38 migration
    #: reads them once from the store (on when any of them was on) and
    #: leaves them there; nothing else reads them. Restart to apply.
    "camera_profiles_beta":      False,
    #: Beta (4.3.138, `workflow.bw_mode`): pictures in the printer's own black
    #: and white mode. Its presets in Create Chart, and what the other tabs
    #: say about such a chart. Restart to apply; off = 4.3.137.
    "bw_mode_beta":              False,
    #: "Don't show this again" in the window such a preset opens with.
    "bw_mode_hide_chart_info":   False,
    #: The window for corrected copies: the folder the person chose for them
    #: ("" = "To be printed" in the profile's project), and the profile
    #: (its greyscale.icc) they were last saved with.
    "bw_pictures_folder":        "",
    "bw_pictures_last_profile":  "",
    #: … how the copies are saved ("tiff8", "tiff16", "jpeg", and the quality
    #: of a JPEG, 60 to 100), and which view it was left in ("side", "one").
    #: Remembered at once, there is no button for it.
    "bw_pictures_file_type":     "tiff8",
    "bw_pictures_jpeg_quality":  95,
    "bw_pictures_view":          "side",
    #: Same Beta (Preferences > Paths > "Raw photos", shown only while it is
    #: on): a LibRaw the user chose instead of the one that comes with ChromIQ
    #: ("" = that one), where Adobe DNG Converter is ("" = found by itself),
    #: and which of the two reads a raw photo first (workflow/raw_photo.py).
    "raw_libraw_path":           "",
    "dng_converter_path":        "",
    "raw_reader_route":          "builtin",
    #: Beta (Settings -> Beta): the X-Rite i1Pro 2's indicator lights while the
    #: ChromIQ chart-reading engine measures (2026-11-13): white while the
    #: instrument waits for the user, off while it calibrates or measures.
    #: Off = exactly 4.3.32: the helper is started without --i1pro2-lights and
    #: the driver never sends a light request. Read at every Start.
    "i1pro2_lights_beta":        False,
    #: Inside that option (2026-11-13; the i1Pro 2 and, since 2026-11-14, the
    #: i1Pro 3 / 3 Plus; the key keeps its first name): what the lights show.
    #: The i1Pro 2 patterns were recorded on firmware 634; no firmware is
    #: refused (the firmware is logged at Start). True =
    #: "ready light and result signals": a ready light, green twice after a
    #: reading ChromIQ accepted, red twice after one it refused or asks to
    #: read again (--lights-signals). False = the first item ("ready light;
    #: the instrument's own green / red (i1Pro 3)"): an i1Pro 2 exactly as in
    #: 4.3.33 (ready light only), an i1Pro 3 exactly as in 4.3.34 (green / red
    #: only say the instrument took a reading). A 4.3.33 user who had the
    #: option on keeps False (schema 34); a 4.3.34 user keeps what is stored.
    "i1pro2_lights_signals":     True,
    #: ...and during a hand-held reading (both generations since 2026-11-14).
    #: False = "off during a reading", exactly 4.3.33 / 4.3.34 (the cautious
    #: choice: the project has not compared
    #: readings with the lights on). True = "left on during a reading", as
    #: X-Rite's i1Profiler does by hand (--lights-during-reading).
    "i1pro2_lights_during_reading": False,
    #: ...and (4.3.52; the owner, 2026-11-20: "could we allow the user to set
    #: the timing himself with recommendations of what was measured inside
    #: i1profiler and leave more room than that to the bottom end?") the
    #: i1Pro 2's quiet time before a reading, in seconds: how long ChromIQ
    #: keeps a measurement back after the instrument's light changed. 2.1 =
    #: 4.3.37's own value (the study of 2026-11-20 does not support less for
    #: ChromIQ's driver); 0 to 10. Not 2.1 = --lights-quiet-ms; 2.1 = the
    #: command line stays as it was. The i1Pro 3 has no quiet time.
    "i1pro2_lights_quiet_s":     _LIGHTS_QUIET_DEFAULT_S,   # 2.1, written once
    #: ...and (4.3.130; the owner, 2026-12-25: a way for one tester to try it
    #: "without any regression for others"): in a hand dual scan with result
    #: signals, the red light right after a refused first pass instead of only
    #: after the closing press (--lights-red-at-once). OPT-IN. Off = the command
    #: line and every byte sent as before. 4.3.131: the SHORT red, because
    #: 4.3.130's failed on a real i1Pro 2; not tried on an instrument yet. A key
    #: of its own, on purpose: an "i1pro2_red_at_once" = on stored by 4.3.130 is
    #: never read, so the person decides again.
    "i1pro2_red_short_at_once":  False,
    #: 4.3.131: readings brighter than paper can be that were seen, and those
    #: the person kept anyway, so nothing is asked twice
    #: (workflow/too_bright.py). No control in Preferences.
    "too_bright_marks":          "",
    #: ...and (4.3.53; the owner, 2026-11-20: "repurpose the one waiting time
    #: option to all of the waiting times") the other waits around a reading,
    #: in seconds, each default written once in core/instrument_waits.py: after
    #: the dual scan's blue light, from a first pass's end to that light, and
    #: ArgyllCMS's lamp wait before every dark reading of an i1Pro / i1Pro 2
    #: (not part of the lights). Passed to a helper that names
    #: "instrument_waits" as --lights-blue-quiet-ms, --lights-blue-after-ms and
    #: --lamp-off-ms. A tester may set one by a line in the settings file.
    _WAITS.BLUE_QUIET.key:       _WAITS.BLUE_QUIET.default_s,
    _WAITS.BLUE_AFTER.key:       _WAITS.BLUE_AFTER.default_s,
    _WAITS.LAMP_OFF.key:         _WAITS.LAMP_OFF.default_s,
    #: after 4.3.54: the i1Pro 2's own lamp wait (schema 36,
    #: `_migrate_i1pro2_lamp_wait`)
    _WAITS.I1PRO2_LAMP_OFF.key:  _WAITS.I1PRO2_LAMP_OFF.default_s,
    #: Beta (Settings -> Beta, 2026-11-14): the i1Pro 2 / i1Pro 3 ruler check
    #: (stage 1, CHECK ONLY; workflow/ruler_check.py). With the ChromIQ
    #: chart-reading engine: after each strip the ruler's travel, direction and
    #: speed, one question for an accepted strip the ruler says was clearly not
    #: covered, and a diagnostics file per measurement in the run's reports/.
    #: The i1Pro 2 is asked for its ruler (two bits in the measure command and
    #: the ruler channel 0x85, as X-Rite's i1Profiler does); the i1Pro 3 gets
    #: nothing new. Values and patch assignment never change. Off = the helper
    #: is started without --ruler: exactly the base branch. Read at every Start.
    "ruler_check_beta":          False,
    #: Beta (Settings -> Beta, 2026-11-16): the margin tolerance (i1Pro 2,
    #: needs the ruler check; native/chartread_helper/chromiq_margin.c). A
    #: strip ArgyllCMS's patch finder refuses ONLY because the white paper
    #: margin at a row end was counted as a patch, or because the recording
    #: began without white paper before the row, is kept when its colours and
    #: the ruler clearly show it is the expected strip; it then goes through
    #: every ordinary check. A reading accepted today never changes. Off = the
    #: helper is started without --margin-tolerance. Read at every Start.
    "margin_tolerance_beta":     False,
    #: Preferences > Measurement, "Save M0, M1 and M2: X-Rite i1Pro 3" (a Beta from
    #: 2026-11-15 until 4.3.138; the key keeps its name so that a stored choice counts:
    #: a stored "off" stays off). `workflow.i1pro3_conditions`. The chart-reading
    #: engine keeps the two conditions -F did not choose from the same pass
    #: in the run's conditions/ folder, and Build Profile offers them. Nothing
    #: new is sent to the instrument. Off = the helper is started without
    #: --condition-dir. Read at every Start.
    "i1pro3_conditions_beta":    True,
    #: Preferences > Measurement (the owner's decision of 2026-12-27:
    #: it leaves Beta): the X-Rite i1Pro 2 dual scan, ONE setting with three
    #: values (`workflow.dual_scan.session.CHOICES`): "m1_m2" (the default: two
    #: passes only when M1 or M2 is chosen in the Measure tab), "always" (every
    #: strip twice) or "off" (no new dual scan; M1 / M2 files that exist stay
    #: usable). It does not depend on the i1Pro 3 Beta above. Read at every
    #: Start. A store of 4.3.134 or earlier gets its value once from the two
    #: Beta keys below (schema 41, `_migrate_dual_scan_one_setting`).
    "i1pro2_dual_scan":          "m1_m2",
    #: The Beta's two keys (4.3.45 to 4.3.134). NOTHING READS OR WRITES THEM
    #: any more except the migration steps; they stay in the store so that an
    #: older version of ChromIQ still finds what it stored.
    "i1pro2_dual_scan_beta":     False,
    "i1pro2_dual_scan_mode":     "m1_m2",
    #: 4.3.54 (the owner, 2026-11-20): the dual scan's notes in the Measure
    #: tab's status line that the person switched off with "Don't show this
    #: again", one word per kind, comma separated ("will_run", "m0_chosen",
    #: "cannot:<reason>"). Restore Factory Defaults brings them back.
    "dual_scan_notes_hidden":    "",
    #: 4.3.54: the reason the instrument or its calibration gave the last time it
    #: ended the dual scan (no UV light, no factory data, the tile reading with
    #: the UV light failed), said in the note before the next START; "" after a
    #: good dual calibration.
    "dual_scan_last_cannot":     "",
    #: The instrument the dual scan is for (2026-11-18, the owner;
    #: `workflow.dual_scan.instrument_model`): "i1pro2", "other" or "" (ask),
    #: the instrument's own name when it reported itself, and whether the
    #: instrument ("reported") or the person ("chosen") said so. Written only
    #: unless the dual scan is "off"; shown in Preferences > Measurement.
    "dual_scan_instrument":        "",
    "dual_scan_instrument_name":   "",
    "dual_scan_instrument_source": "",
    #: Beta (Settings -> Beta): also write the "turned" i1Profiler chart files
    #: (`workflow.i1profiler_turned`) into a chart's exports/ folder, so the
    #: printed ChromIQ sheet can be read in i1Profiler too after a quarter
    #: turn (i1Pro 2 and i1Pro 3 only). Off = exactly the files and log lines
    #: of 4.3.16; the layout is measured in i1Profiler 3.8.8, a real read with
    #: an instrument is not tested yet.
    "i1profiler_turned_export":  False,
    #: Beta (Settings -> Beta): Konica Minolta FD-9 support, written and
    #: contributed by lessbones (PR #213). Off = exactly 4.3.21: no FD-9 in
    #: any list, no FD-9 panel, no chart read for it. Restart to apply
    #: (`workflow.fd9.support`).
    "fd9_support_beta":          False,
    #: Beta, the row under FD-9 support: how far an FD-9 chart is turned ON
    #: SCREEN, in degrees clockwise (0 = off, 90, 180, 270). Display only:
    #: chart files and printing never change. No effect while FD-9 support
    #: is off (`workflow.fd9.support.display_rotation`).
    "fd9_display_rotation":      0,
    #: The FD-9's Ethernet address (moved here from a separate QSettings
    #: domain, so CHROMIQ_SETTINGS_FILE sandboxes it too). Only read or
    #: written while FD-9 support is on.
    "fd9_host":                  "",
    #: Beta (Settings -> Beta): X-Rite i1iO scanning table, i1iO 2 with an
    #: i1Pro 2. This first step makes charts only and sends nothing to any
    #: table. Off = exactly 4.3.32. Restart to apply (`workflow.i1io.support`).
    "i1io_support_beta":         False,
    #: ...and its table drive (build step 9, 2026-11-17): the version of the
    #: one-time explanation (M-I1IO-DRIVE-CONSENT) the person agreed to on
    #: this computer (0 = never; a changed text raises the version and asks
    #: again). Only read or written while the Beta is on. 2026-12-01 (Basti):
    #: "Guided, step by step measurement" (i1io_table_ask_after_each_step) is
    #: removed; a stored value of it is ignored.
    "i1io_table_consent_given":  0,
    #: 4.3.52: Preferences > Beta > "Keep the table's detailed log" (on: every line the
    #: table and ChromIQ exchanged; off: a compact line per movement, and the 300 lines
    #: before anything that stopped; workflow/i1io/table/diagnostics.py). Read once at START.
    "i1io_table_extra_logging": True,
    #: where the table's i1Pro 2 is calibrated: "" or "table tile" = on the
    #: table's tile (the default since the volunteer's table of 17 Nov 2026:
    #: the two places 0.13 dE00 apart, and i1Profiler uses the table's tile;
    #: never asked any more), "own tile" = on its own tile (Preferences > Beta
    #: or the table window's first page).
    "i1io_table_calibration_place": "",
    #: D-4b, decided by the owner on 2026-11-18 ("i guess the tables value because this is
    #: more automated and matches closer"): ON by default, the white of a table measurement
    #: scaled per band to the tile values stored in the table's memory, as i1Profiler does.
    #: Off = the i1Pro 2's own white reference, as in a measurement by hand.
    "i1io_table_stored_tile_white": True,
    #: the table's own "Patch-by-patch mode (-p)" default for a table chart (4.3.45, the
    #: owner): True = patch by patch (the default), False = rows as strips (a first try).
    #: Separate from the hand instruments' -p defaults and the CR30's lock; a target's own
    #: stored -p still comes first (per_target_settings.md).
    "i1io_table_patch_by_patch": True,
    #: AIM AT (the Measure tab's "Aim at (charts without crosses)", 2026-11-29): the table's own
    #: default, kept by Save as Defaults with a table chart loaded; "centres" (as i1Profiler) or
    #: "corners" (the outer corner of each corner patch). A target's own stored value comes first
    "i1io_table_aim_at": "centres",
    #: 4.3.54 ("Row speed", Preferences > Beta, under the i1iO option; the owner, 2026-11-21): a
    #: factor on the speed of a row read as a strip, 0.50 to 2.00 in steps of 0.05. 1.00 = the
    #: speed ChromIQ chooses itself (4.3.53, line for line). The result is kept inside the
    #: speeds i1Profiler was recorded using for rows (40 to 168 mm/s).
    "i1io_table_row_speed_factor": 1.0,
    #: item 80b (2026-11-29, Preferences > Beta, under the i1iO option): a strip row refused only
    #: for its readings, after its move ended with both arrivals confirmed, is read once patch by
    #: patch by itself instead of asking, and a page's "rest patch by patch" question is not
    #: asked. ON by default since 2026-11-30 (Basti, after the table owner's first real-table
    #: run of 4.3.76). Off = 4.3.73, line for line. Per computer. Preferences writes the key
    #: only when the box CHANGES, so a store without it never touched the box (it gets this
    #: default) and a stored False was switched off by hand (it stays off)
    "i1io_table_auto_patch_fallback": True,
    #: the offer after a clean strip measurement was answered "Not now": not offered again
    "i1io_table_strip_offer_declined": False,
    #: Beta (Settings -> Beta): X-Rite i1iSis family charts, laid out by
    #: ChromIQ and measured in i1Profiler. Off = 4.3.37 except the one stated
    #: exception: the old printtarg entry "i1iSis (via i1Profiler)" is gone
    #: for everybody (`data.patch_db.REMOVED_INSTRUMENT_CODES`). Restart to
    #: apply (`workflow.isis.support`).
    "isis_charts_beta":          False,
    #: Beta sub-option of "X-Rite i1iSis charts" (Preferences > Beta):
    #: START on an i1iSis chart drives the i1iSis from ChromIQ (a first try,
    #: issue 219). Off = START shows the i1Profiler steps as before. Read at
    #: START (`workflow.isis.drive.support`).
    "isis_drive_beta":           False,
    #: Beta (Settings -> Beta): Barbieri Spectro 100xy charts, laid out by
    #: ChromIQ and measured in Barbieri's own program (Spectro32 or
    #: Gateway). Off = no Barbieri entry anywhere, nothing of it loaded.
    #: Restart to apply (`workflow.barbieri.support`).
    "barbieri_chart_beta":       False,
    #: Beta (Settings -> Beta, #215): custom page size in mm with fractions,
    #: in inches or as an exact pixel count, a resolution above 1200 guarded
    #: by a memory budget, and the TIFF's resolution in pixels per inch. Off =
    #: exactly 4.3.42. Restart to apply (`workflow.page_output.support`).
    "page_output_beta":          False,
    #: The page-output Beta's "Units" in Create Chart > Manual: "mm", "in" or
    #: "px" (pixels: the custom page size only). A personal preference, not
    #: part of a target, a preset or a chart; lengths are stored in mm
    #: whatever it says (`ui/dialogs/length_units.py`).
    "page_output_units":         "mm",
    # Qt's QSplashScreen burns ~1 s inside its own show() waiting on a
    # condition that never becomes true; the plain window paints the same
    # pixmap in 9-66 ms. This restores the old one if it ever matters.
    "splash_classic":            False,
    # Faster instrument connection: skip Argyll's slow phantom-serial-port probe
    # (macOS Bluetooth/debug ports, Linux rfcomm) so a USB spectro connects
    # nearly instantly. Default on; real USB-serial adapters are never excluded.
    "fast_instrument_connect":   True,
    # Automatic calibration retries (#126, mavtop): how many extra times the
    # chart-reading engine retries a failed instrument calibration before giving
    # up. An ageing i1Pro's lamp can need several strikes to burn in, so a higher
    # value rescues instruments that fail the first attempt. 3 = 4 tries in total.
    "cal_auto_retries":          3,
    # Measurement report (#126, Knut): when True, ChromIQ builds and saves a
    # dated accuracy report (mean/worst ΔE, worst patches, white/black) to the
    # run's reports/ folder after every measurement, so reports of the same
    # chart accrue and can be compared over time (ink/printer/instrument drift).
    "save_measurement_report":   True,
    # Measurement Report limit sets (#182). The two old keys
    # `report_pass_threshold_avg` / `_max` (one number for the three averages,
    # one for the two maxima) were replaced by per-row limits in named sets;
    # schema 23 folds a changed pair into `compliance_set_overrides` on the
    # ChromIQ default set so nobody's verdicts move. The overrides blob is
    # `{set_id: {row_id: number | null}}` and holds only the cells the user
    # changed, so a changed factory value still reaches everyone who did not.
    "compliance_set_overrides":  "",
    # The limit set a NEW report starts on, unless its profile run has a
    # default of its own chosen in Edit limits (Knut D18/D20, K31).
    "compliance_default_set":    "chromiq_default",
    # (K31: "compliance_allow_edit_after_measurement", which let the report
    # window's "Unlock this run's limits" be ticked after a run's first
    # verification, is retired with the run lock. A value already stored is
    # left where it is and read by nothing.)
    # Which limit-set columns the Report limits window shows when opened from
    # Preferences (JSON list of set ids; "" = all). Per RUN when opened from
    # the report window (Knut K-b), stored in the run's meta.json instead.
    "compliance_columns_shown":  "",
    # Measurement Report DEFAULTS (Knut, 2026-09-18, B8-388). The three values
    # a report is made with when nothing else decides: the window opening on a
    # run that has generated no report, "New report…" chosen in "Report shown",
    # and the report ChromIQ writes by itself after a measurement.
    #
    # The TYPE belongs to the run (D9) and this is the fallback for a run that
    # never chose one: *"The type belongs to the run, yes, but the default
    # should be the 'Full colour check'."*
    #
    # The two view tick boxes are default ON: *"These shall be default ON.
    # however, during automatic saving of a report during measurement, these
    # are always OFF (that is natural because it is one measurement only)"* —
    # so the automatic record does NOT read these two, by his rule.
    #
    # There is deliberately no "judged against" default beside them: *"The
    # Report Limits button contain the Judged Against default chosen, so no
    # separate selection box is needed"* — it is `compliance_default_set`.
    "report_default_type":       "t2_full_colour_check",
    # "report_default_show_all_runs" was removed with the box it defaulted
    # (B8-590, Knut 2026-09-20). A settings file written before that keeps the
    # key; nothing reads it, and `AppSettings` does not mind an extra one.
    "report_default_show_details":  True,
    # Measurement Report title/filename prefixes (#130, Knut). The report picks
    # the profiling or verification prefix from whether its measurements carry
    # the CHROMIQ_VERIFICATION marker; the full title/filename is
    # "<prefix>[ - <profile name>] - <date_time>". "report_add_profile_name"
    # inserts the profile (chart) name before the date. Editable in Settings →
    # Reports.
    "report_title_profiling":    "Measurement Report - Profiling of Printer",
    "report_title_verification": "Measurement Report - Verification of Profile",
    # #182 K30 (challenge B, B2): a calibration's report was titled with the
    # profiling line.
    "report_title_calibration":  "Measurement Report - Calibration of Printer",
    "report_add_profile_name":   True,
    # Patch-reading error limits (#126, Knut; split in two by #182, Sebastian
    # 5956560815 + Knut 5956552085): the ΔE*ab at which a just-measured patch
    # gets the red outline in the engine's live split-patch preview. WHICH one
    # applies is decided by the chart's own .ti2: a chart whose expected
    # colours are ArgyllCMS's estimate uses the first, a chart made from a
    # profile (keyword ACCURATE_EXPECTED_VALUES "true") the second. The
    # defaults are ArgyllCMS chartread's own WERR_TH / ACC_WERR_TH. Replaces
    # the single "patch_read_warn_de" (schema 25, _migrate_patch_warn_two_limits).
    # (estimated and calibration: 92 since 4.3.126, schema 39, as strict on the
    # D50-adapted expected colours as 95 was before.)
    "patch_read_warn_de_estimated": 92.0,
    # 30 until beta 11 (schema 26, Knut #182 5983470377): see
    # workflow/patch_flags.py ACCURATE_DEFAULT_DE.
    "patch_read_warn_de_accurate":  20.0,
    # Verification charts, judged against the profile's prediction (beta 11,
    # Knut #182 5983470377: "own threshold row"); 10 until beta 17, 5 since
    # (Knut 6070058549; schema 29 drops a stored echo of 10).
    "patch_read_warn_de_prediction": 5.0,
    # BETA 17 (#182, Knut 6082015002 / 6084176226 / 6085694445): every
    # parameter of the misread tests is visible and configurable per chart
    # type, in one table in Preferences ▸ Measurement: the patch error limit
    # for calibration charts, the strip test, the neighbour limit and the
    # colour-neighbour radius for each chart type, and one same-reading
    # tolerance. Keys and defaults: workflow/misread_settings.py. The old
    # "patch_warn_outlier_fence" and "patch_neighbour_buffer_de(_accurate)"
    # are carried over by _migrate_misread_parameters (schema 29).
    "patch_read_warn_de_calibration": 92.0,
    "patch_strip_test_estimated":    True,
    "patch_strip_test_accurate":     True,
    "patch_strip_test_verification": False,
    "patch_strip_test_calibration":  True,
    "patch_neighbour_limit_estimated":    10.0,
    "patch_neighbour_limit_accurate":     5.0,
    "patch_neighbour_limit_verification": 3.0,
    "patch_neighbour_limit_calibration":  10.0,
    "patch_neighbour_radius_estimated":    15.0,
    "patch_neighbour_radius_accurate":     30.0,
    "patch_neighbour_radius_verification": 30.0,
    "patch_neighbour_radius_calibration":  30.0,
    "patch_same_reading_de": 3.0,
    # The neighbour check's own switch (k44, Knut #182 6060201176), one for
    # every chart type.
    "patch_neighbour_check": True,
    # Measurement sound feedback (#131, Phase 1). Master switch lives on the
    # Measure tab; per-event choices and the optional user sounds folder on the
    # Preferences → Sounds / Paths tabs. Off by default (opt-in comfort feature).
    "sound_enabled":             False,
    # --- measurement pace (#131 Phase 2) ---------------------------------
    # Warn when the instrument is being swiped too fast to gather enough light
    # per patch. The judgement is made in TIME per patch, which is what we can
    # actually measure; when the instrument's sampling rate is known the same
    # threshold is expressed as "minimum samples per patch" (Knut's method:
    # samples ≈ seconds × rate). Rate 0 = not known for this instrument, so no
    # sample count is claimed — ChromIQ never invents that number.
    # Measurement progress bar (#153, Knut): the percentage and coloured fill
    # in the strip above the chart preview while a chart is being measured.
    # Off means neither is shown and no patches are counted.
    "measure_progress_bar":      True,
    "pace_hint_enabled":         True,
    # The pause between pages (jctay, forum 149802; Basti 2026-10-23): after
    # the last strip of a page, and after the last strip of the chart, the
    # reading engine waits so the page can be checked. Off by default, so a
    # measurement goes on exactly as before unless this is switched on.
    "measure_page_pause":        False,
    # Instrument button shortcuts (Basti, 2026-10-25; jctay, forum 149841):
    # a double or triple press of an i1Pro's or ColorMunki's button moves the
    # reader. OFF by default, and off means the engine is started exactly as
    # before (no --gestures), so nothing waits and nothing changes. The two
    # actions are "none", "back", "forward", "next_unread" or "pause"; an
    # unknown stored value reads as "none". The wait is in milliseconds,
    # clamped to 300..1500 where it is used.
    "button_gestures_enabled":   False,
    "button_gesture_double":     "back",
    "button_gesture_triple":     "next_unread",
    "button_gesture_wait_ms":    600,
    # The expected · measured label (the "legend chip") on the Measure tab's
    # chart preview (Basti, 2026-10-23): on by default, so everybody keeps it.
    "measure_preview_legend":    True,
    "pace_min_samples":          8,
    "pace_min_patch_ms":         100,
    # How close to the limit a strip has to be before it is called "close to
    # the limit", as a percentage of the instrument's own limit (#149, Knut
    # 2026-08-14). It was a fixed 35%, wide enough to call a 521 ms strip
    # "close" to a 400 ms limit. 0 = only ever warn about a strip that is
    # genuinely too fast.
    "pace_marginal_percent":     10,
    # Strip length used for the live "fastest a strip may be read" figures in
    # Preferences → Measurement. Per instrument since #130 (Knut, 2026-07-29):
    # pace_estimate_patches_<model>, seeded from measure_pace.ESTIMATE_PATCHES.
    "pace_sample_hz_i1pro":      0.0,
    "pace_sample_hz_colormunki": 0.0,
    "sound_folder":              "",     # blank = the bundled default pack
    # Wake the audio device with an inaudible clip before playing a real sound
    # (#148). OFF, and staying off unless a user asks for it: on the machine
    # this was written for it silenced every sound in the app instead of making
    # the first one louder. See core.sound.warm_up_enabled for the full story.
    "sound_warm_up_device":      False,
    # ONE source of truth, spliced in below from core.sound.DEFAULT_CHOICE.
    # These used to be written out again here, and the second copy quietly won:
    # changing a default in core.sound had no effect at all, because AppSettings
    # answered from its own stale copy first (found while giving Knut the
    # defaults he asked for in #148).
    # "Read again & average" — master switch. OFF (default) restores the classic
    # behaviour: a finished full read proceeds straight to Build Profile. ON adds
    # the post-read completion dialog offering measure-again / average.
    "averaging_enabled":         False,
    # When averaging is enabled, how repeated reads are combined: "mean" | "median"
    # (median == argyll `average -e`; only differs from mean at 3+ reads)
    "average_method":            "mean",
    # UI state
    "window_geometry":           None,
    "active_tab":                0,
    # False since #130 (Knut, 2026-07-29): "When starting fresh, it should
    # always start in first tab." Switch it on in Preferences → General to have
    # ChromIQ reopen wherever you left off.
    "restore_last_tab":          False,
    "restore_last_session":      False,
    # The "Location being edited" line under the Profile-run bar. Sebastian
    # asked (#130, 2026-07-31) whether it could be hidden to simplify the
    # interface for people who never run verifications; Knut agreed, and settled
    # the wording and the polarity: *"I prefer 'Show the location being edited',
    # enabled shows."* Default ON — when file handling goes wrong that line is
    # the first thing anyone looks at, so hiding it by default would cost the
    # one detail that usually explains the problem.
    "show_location_being_edited": True,
    "appearance":                "auto",   # "light" | "dark" | "auto"
    "language":                  "en",     # ISO code; applied on restart (core/i18n.py)
    # When True, file open/save/folder pickers use the OS-native dialog instead
    # of ChromIQ's themed one. Native is much faster to populate on Windows, but
    # it's the OS's own dialog: it can't carry ChromIQ's custom sidebar shortcuts
    # or the built-in image-preview pane (Qt/OS limitation — see ui/widgets.py).
    "use_native_file_dialogs":   False,
    # Build Profile's "Name the installed copy after the description": ON by
    # default (Knut, 2026-10-20, K2). OFF, every run of a project installs
    # under the project's one file name, so run 2's Install found run 1's copy
    # ("A profile with this name is already installed") while the two
    # descriptions differ. A choice the person makes is kept, as before; it is
    # an install preference (your setup), not a per-run setting.
    "install_named_by_description": True,
    "show_welcome_dialog":       True,
    "show_splash":               True,     # startup branding splash (main.py)
    "window_maximized":          False,
    "window_fullscreen":         False,
    # Session restore — only the target name is stored; every artefact path is
    # derived from the project's current run on restore (see main_window).
    "session_target_name":       "",
    # #134: remembered choices in the "chart already has a measurement" prompt.
    "overlay_prompt_show_overlay": True,
    "overlay_prompt_resume":       False,
    # #130: the open project's actual folder when it's nested in a sub-folder of
    # the ChromIQ folder (blank for a direct child). Restores nested projects.
    "session_project_root":      "",
    # Diagnostics — off by default; flip to True to log per-strip highlighter
    # math (id, global_idx, page, local_idx) to chromiq.log for investigating
    # detection drift.
    "debug_highlighter":         False,
    # Margin inspector (Create Chart) — measure the realised page margins of the
    # generated preview, compare to per-(instrument, paper+orientation) minimum
    # thresholds, and flag violations for jig/rig users.
    "margin_inspector_show":     True,    # show the "Measured from Preview" frame
    "layout_info_show":          True,    # show the "Chart layout information" panel
    "margin_violation_notify":   True,    # warn when a measured margin < threshold
    # Whether the red warning paragraph in "Measured from Preview" is open.
    # Basti, 2026-09-13: *"the red warning text in the measured from preview
    # section can become quite a lot in some instances. can this be made
    # collapsible and the app remembers the state it was in so it does not
    # always take up this much space?"* Open by default, because a warning
    # nobody has hidden yet is one nobody has read yet; once it is shut it
    # stays shut, across charts and across restarts.
    "margin_warnings_expanded":  True,
    # Whether the two frames under the Create Chart preview ("Measured from
    # Preview" and "Chart layout information") are folded away by the round
    # button in the preview's bottom right corner (Basti, 2026-11-14). A view
    # choice of the window:
    # not per target, not in a preset. Open by default.
    "preview_details_collapsed": False,
    # The same button on the Measure tab hides the strip reading times and
    # nothing else (the owner, 2026-12-30), under the upright and beside the
    # turned chart. A view choice of the window too, the same for every module
    # and run type. (Up to 4.3.140 "measure_details_collapsed" also hid the
    # verdict and the auto-save note; it is not read any more, so that nothing
    # stays hidden from then.)
    "measure_strip_times_hidden": False,
    # The chart is shown turned, its strips lying across (ui/turned_view.py):
    # for each tab, and separately for portrait and landscape pages. View
    # choices of the window as well.
    "measure_chart_turned_portrait":  False,
    "measure_chart_turned_landscape": False,
    "create_chart_turned_portrait":   False,
    "create_chart_turned_landscape":  False,
    "margin_guides_show":        False,   # dotted threshold guide lines on preview
    "margin_measured_guides_show": False,  # long dotted lines at the measured margins
    "margin_coords_show":         False,   # cross-hair + paper-mm/inch readout on pointer (#29)
    # Beta 12 (Basti, 2026-10-08): the chart preview of Create Chart, Print
    # Chart and Measure shows a run's page as on paper (soft-proofed through
    # the run's profile); True shows the device values instead. One choice for
    # the whole app, not per target, switched by the preview's indicator or
    # Ctrl+Y / Cmd+Y. Nothing printed depends on it.
    "preview_show_device_values": False,
    # Beta 14 (Basti, 2026-10-08): Simulate paper white in that view: the
    # run's profile read absolute colorimetric, so the paper shows its own
    # tone (Photoshop's Simulate Paper Color). Off (the paper as the screen's
    # white) is the beta-12 look. One choice for the whole app, switched by
    # the button inside the preview's open indicator. Nothing printed reads it.
    "preview_simulate_paper_white": False,
    # The grey hairline at the paper's edge in every chart preview (Knut,
    # 2026-12-03, point 6), switched in Preferences > General (promised on
    # the forum, 2026-12-04). OFF by default since 4.3.93 (Basti, 2026-12-05):
    # a 4.3.92 install that never touched the box stored nothing (Preferences
    # writes it only when it changes), so it reads off; a value the person
    # saved stays as they set it. Display only, never in a TIFF.
    "preview_paper_edge": False,
    # Ruler helper markers (#152, Knut): short dashes printed along all four
    # page edges so a ruler can be laid on the sheet while measuring. These are
    # printed into the chart, not a preview overlay.
    "helper_markers_show":        False,
    "helper_marker_edge_mm":      2.0,
    "helper_marker_len_mm":       2.0,
    "helper_marker_per_patch":    3,       # dashes along one patch, both ends counted
    "helper_markers_top_bottom":  True,    # dashes along the top and bottom edges (#164)
    "helper_markers_sides":       True,    # dashes down the left and right edges (#164)
    "declutter_on_load":          True,    # tidy legacy flat folders into v2 subfolders on file load (#36)
    "export_shuffled_pxf":        False,   # also write a patch-order-shuffled i1Profiler .pxf copy (Nelson)
    "margin_thresholds":         "",      # JSON blob; "" → default_margin_thresholds()
    # Scanner/camera profiling: misalignment-check thresholds (Knut #108).
    # Editable in Settings → Scanner; the defaults carry a buffer for real
    # scans (noisier than the built-in demo images).
    #   (the ΔE-vs-aims share check was retired in beta.130 — real prints
    #   can't reach the chart's ideal aims, so it flagged aligned scans)
    "scanner_selfcheck_peak":    30.0,    # colprof self-check peak err → warning
    "scanner_selfcheck_avg":     12.0,    # …AND avg err must exceed this too
    # Check-alignment probe verdict: the user's position competes with the
    # 8-direction probe star on Knut's normalised scale (best probe = 1,
    # worst = 0). Calibrated on his real Wolf Faust scan so a 25 % grid
    # offset flags and ≤15 % passes at 50 % sample area (#108).
    "scanner_check_agreement":   0.85,
    # Review 5 (2026-09-03): three floors for "is the data about to become a
    # profile actually this chart, in full?" — see workflow/scan_read_check.py.
    # All three are deliberately generous, because a check that cries wolf on a
    # legitimate scan is worse than the silence it replaces: the same user then
    # clicks past the real one.
    #   coverage — the share of the chart's patches the reference file names.
    #     A reference holding a correct SUBSET of the target builds a profile
    #     from that fraction of the sheet with every indicator green. 0.97
    #     leaves room for an id-naming quirk without letting a sixth of the
    #     chart go missing.
    #   agreement — scan_reference_correlation's floor. Good reads measured
    #     +0.940 to +0.972 across 30 reads on two targets; broken ones -0.60 to
    #     +0.14. 0.25 sits between them AND well under the ρ≈0.5 a saturated
    #     LaserSoft target reaches on a perfect read (the case the 0.85 above
    #     exists for).
    #   clipped — share of patches at either end of the device scale. The
    #     highest legitimate reading measured was 9.7 % (an extreme warm cast);
    #     profcheck against the read's own data stays under 1.1 ΔE up to 16 %
    #     and reaches 5.97 at 39 %. 0.15 is 1.55x the worst legitimate case.
    "scanner_min_coverage":      0.97,
    "scanner_min_agreement":     0.25,
    "scanner_max_clipped":       0.15,
    # Beta 8 added two more, for the two ways the same window told the user a
    # bad profile was a good one (B8-01, B8-03).
    #   min_highlight — where the chart's OWN white landed on the device scale,
    #     0-100, as the median of the largest device channel over the patches
    #     the reference calls near-white. Everything above is scale-invariant
    #     and an exposure slip is pure scale: Knut's own Wolf Faust sheet
    #     darkened 30 % leaves coverage unchanged, agreement +0.9839 → +0.9838
    #     and the clipped share unmoved by one patch, so the build is silent
    #     while the profile is 21.7 ΔE out (×0.18: 177.9 ΔE, still silent).
    #     Measured over 74 reads — Knut's ten real IT8 sheets 72.92–79.82, the
    #     app's own demo for all 25 bundled and Argyll targets 80.96–94.34, and
    #     nine legitimate variations (γ1.8, γ2.6, matte paper, a transparency
    #     tone scale, a warm and a cool cast, a scanner running hot, 16-bit,
    #     JPEG q12) 69.57–83.86 — against ×0.85 at 67.84, ×0.70 at 55.85/52.43
    #     and ×0.18 at 14.47. 60 is 9.6 points under the worst legitimate case
    #     and 12.9 under the worst that came off real hardware. It declines
    #     entirely when the reference names no near-white patch.
    #   min_fit_support — DISTINCT reference colours the profile is fitted to.
    #     colprof's self-check is measured against the rows it was fitted to,
    #     so it is smallest exactly when there is least to fit: a reference
    #     whose every id reads A1 scores a perfect 0.007, better than any
    #     correct build. An error floor cannot separate that — the app's own
    #     ColorChecker demo builds at 0.059 — but a count can: 1 for both
    #     degenerate references measured, 21 for the smallest target anybody
    #     ships (MLG), 24 ColorChecker, 288 Wolf Faust, 864 ISO 12641-2.
    "scanner_min_highlight":     60.0,
    "scanner_min_fit_support":   10,
    # Flank override (Knut's derivative design): patch borders are LINES of
    # high spatial gradient (centred, two scales — symmetric in all 8
    # directions); a box is ON an edge when 3+ CONNECTED sub-cells of its
    # 11x11 grid carry a peak above the grain floor (a line crosses adjacent
    # cells, dust scatters) AND the box is clean at some nearby position.
    # The box's value is its 3rd-hottest cell, minus the page's grain floor,
    # over the page's luminance range — a normalised gradient PEAK, not a
    # step height between neighbouring cells.
    #
    # Both numbers come from scripts/scanner_edge_study.py run on Knut's two
    # real 600 dpi IT8 scans, against scanin's own placement (#119). Boxes
    # over the limit, per case:
    #                          aligned  +5%  +10%  |  +20%  corner-pull
    #   Wolf Faust  @0.20            1    1     2  |   131        4
    #   LaserSoft   @0.20            2    2     1  |   258      160
    # so min_boxes must exceed 2 and not exceed 4 → 3, which is exactly the
    # number Knut specified in the #108 design. 2 raises a false alarm on his
    # own aligned LaserSoft (its printed bars are real edges near box rims);
    # the 7 previously shipped misses the pulled-corner case entirely, since
    # only a handful of patches near that corner ever straddle a border.
    "scanner_flank_limit":       0.20,
    # 0 = edge detection off (the other misalignment checks stay active).
    "scanner_flank_min_boxes":   2,
    # How many interconnected sensing sub-cells inside ONE reading box must
    # carry an edge — in a straight run, since a border is a line — before
    # that box counts as sitting on an edge (Knut, #119). Guards against
    # grain and specs, which light scattered or compact cells. The count is
    # LITERAL cells of the actual sensing grid (6 means 6 — Knut rejected a
    # round that converted it to a reference scale); max 20 = 20 of the 30
    # cells on a side of the 30×30 grid. 8 is Knut's pick: 6 was already
    # clean on his scans, 8 adds buffer.
    "scanner_flank_min_cells":   8,
    # Bumped by AppSettings.migrate() — see SETTINGS_SCHEMA.
    "settings_schema":           0,
    # Settings → Paths (Knut #108): where "Install profile" copies the .icc.
    # Empty = the platform's per-user colour-profile folder.
    "profile_install_dir":       "",
    # Strip-indicator styling (Knut #93): the per-chart detail controls moved to
    # Settings → Chart Layout. These are the app-wide styling for EVERY engine
    # chart — but only for a recipe that carries no style of its own
    # (`LayoutRecipe.label_style_explicit`); a preset or chart that names its
    # own label style keeps it, and these are then just the seed a NEW chart
    # starts from (Knut, 4.1.5-beta.6). Keys mirror the
    # LayoutRecipe.indicator_*/underline_*/strip_label_offset fields.
    "strip_indicator_font":          "JetBrains Mono",
    "strip_indicator_size_mm":       0.0,   # 0 = auto (instrument text height)
    "strip_indicator_bold":          False,
    "strip_indicator_italic":        False,
    "strip_indicator_rotation":      0,     # 0 | 90 | 180 | 270
    "strip_indicator_align":         "left",
    "strip_label_offset_mm":         0.0,
    # …and across the page: + right, - left (Basti, 2026-10-24).
    "strip_label_offset_x_mm":       0.0,
    # …and the ROW labels' own rotation (Basti, 2026-10-25).
    "row_indicator_rotation":        0,     # 0 | 90 | 180 | 270
    "strip_underline_mode":          "off",  # "off" | "colored" | "black"
    "strip_underline_thickness_mm":  0.5,
    "strip_underline_gap_mm":        0.5,
}

# Map LayoutRecipe styling field → its settings key, so the panel and the
# recipe-overlay helper agree (Knut #93). show_strip_indicators stays per-chart
# (it's a layout decision, not styling — presets keep it).
INDICATOR_STYLE_KEYS = {
    "indicator_font":          "strip_indicator_font",
    "indicator_size_mm":       "strip_indicator_size_mm",
    "indicator_bold":          "strip_indicator_bold",
    "indicator_italic":        "strip_indicator_italic",
    "indicator_rotation":      "strip_indicator_rotation",
    "indicator_align":         "strip_indicator_align",
    "strip_label_offset_mm":   "strip_label_offset_mm",
    "strip_label_offset_x_mm": "strip_label_offset_x_mm",
    "row_indicator_rotation":  "row_indicator_rotation",
    "underline_mode":          "strip_underline_mode",
    "underline_thickness_mm":  "strip_underline_thickness_mm",
    "underline_gap_mm":        "strip_underline_gap_mm",
}


# ---------------------------------------------------------------------------
# Margin-threshold seed defaults
# ---------------------------------------------------------------------------
# Per-(instrument, paper+orientation) minimum margins (mm) the inspector warns
# below. Keyed "<instrument>|<paper> <Orientation>". These are *editable seed
# values* (a starting point users adjust to their own rig), NOT physical minima.
# The i1Pro values come from the X-Rite/enlarged-ruler analysis (≈11 mm white
# run-up on the narrow side, the label side ending up larger). ColorMunki seeds
# are derived empirically from the shipped, practically-tested presets
# (scripts/derive_margin_seeds.py).
#
# The white run-up the i1Pro/ColorMunki needs is along the **scan direction**
# (the strip length). printtarg lays strips down the page, so for a *portrait*
# sheet the scan-direction edges are Top and Bottom; for *landscape*, Left and
# Right. Cross-scan side margins (the other pair) aren't the binding constraint,
# so they're left at 0 (unchecked) — which also stops shipped presets (e.g. the
# i1Pro A4 chart's 8 mm cross-scan margin) from false-alarming. ColorMunki values
# are derived empirically from the shipped, practically-tested presets
# (scripts/derive_margin_seeds.py: Top ≈ 24 mm, Bottom ≈ 11 mm) and rounded just
# below the smallest known-good margin so those presets read OK out of the box.
_I1_DESC = "i1Pro ruler / jig"
_CM_DESC = "ColorMunki ruler / jig"
# Knut #82: thresholds are 10 mm sides/bottom + 24 mm Top (label edge) for the
# i1Pro, and 6 mm sides/bottom + 24 mm Top for the ColorMunki. ColorMunki uses
# the same values for *every* paper size, so its seeds cover all papers × both
# orientations; the i1Pro table lists the orientations its presets actually use.
# (Top is still tentative — editable per combo.)
_MARGIN_PAPERS_ALL = ("A4", "Letter", "A3", "A3+", "A2", "Tabloid", "Legal")


def _seed_rows(instr, desc, side, top, combos, bottom=None):
    """*bottom* defaults to *side*, which is what every instrument used before
    the ColorMunki gained its own bottom margin (Knut, #131 2026-07-27)."""
    b = side if bottom is None else bottom
    return {
        f"{instr}|{paper} {orient}":
            {"L": side, "R": side, "T": top, "B": b, "desc": desc}
        for paper, orient in combos
    }


# i1Pro confirmed values (#82): the primary reading orientation of each common
# paper needs the 26 mm left clip border, 38 mm label-edge top, 9 mm elsewhere;
# every other i1Pro paper/orientation gets a plain 9 mm all round.
_I1_PRIMARY = {"L": 26, "R": 9, "T": 38, "B": 9, "desc": _I1_DESC}
# i1Pro 3+ (#82): the larger body needs a touch more on the clip + label edges
# (28 / 40 instead of 26 / 38); provisional until confirmed.
#: Knut, 2026-09-17: *"change the description for the paper and instrument
#: combinations mentioned to 'i1Pro 3+ XL scanning ruler / jig'"*. The old
#: string is kept below so a stored blob that still holds it can be upgraded
#: without touching a description the user typed themselves.
_I1P3_DESC = "i1Pro 3+ XL scanning ruler / jig"
_I1P3_DESC_BEFORE_SCHEMA24 = "i1Pro 3+ ruler / jig"
_I1P3_PRIMARY = {"L": 28, "R": 9, "T": 40, "B": 9, "desc": _I1P3_DESC}
# A4 / Letter are also on the primary (jig) list in LANDSCAPE: the i1Pro jig
# can read those sheets landscape too, and Knut wants the same clip/label
# margins there as portrait (#125). schema 7 upgrades a stored blob's plain-9
# entries for these two combos in place.
_PRIMARY_COMBOS = (
    "A4 Portrait", "Letter Portrait", "A3 Landscape", "Tabloid Landscape",
    "A4 Landscape", "Letter Landscape")
# The combos that gained the jig margins in schema 7 (used by the migration).
_SCHEMA7_LANDSCAPE_COMBOS = ("A4 Landscape", "Letter Landscape")
_ALL_COMBOS = [(p, o) for p in _MARGIN_PAPERS_ALL
               for o in ("Portrait", "Landscape")]

# i1Pro A4 Portrait and A3 Landscape read a full-height (297 mm) strip; with the
# 38 mm label-edge top a 9 mm bottom leaves a 250 mm strip — over the i1Pro's
# 240 mm strip-length limit, so the default chart never fit. These two combos get
# a 19 mm bottom (297 − 38 − 19 = 240) so the seeded chart is legal (Knut,
# #130 beta-2 test). Letter Portrait (279 mm) already fits and stays at 9 mm.
_I1_TALLBOTTOM_COMBOS = ("A4 Portrait", "A3 Landscape")
_I1_TALLBOTTOM_B = 19


def _i1_primary(combo: str) -> dict[str, Any]:
    """The i1Pro jig margins for *combo*, with the taller bottom on the two
    full-height-strip combos (see :data:`_I1_TALLBOTTOM_COMBOS`)."""
    d = dict(_I1_PRIMARY)
    if combo in _I1_TALLBOTTOM_COMBOS:
        d["B"] = _I1_TALLBOTTOM_B
    return d


# THE i1Pro AND THE i1Pro 3+ ON EVERY OTHER SHEET: ROOM FOR THE STRIP LETTERS
# AND FOR THE INSTRUMENT (4.3.131). These rows held 9 mm at the top like on the
# other sides, while the letters hang from "T" under "Text distance from edge"
# and end below that: a new chart on A3 or A2 printed them onto the first row,
# and there was no bare paper to put the instrument down on. Derivation, as for
# the CR30 below, over every sheet, both layout modes and charts of any number
# of patches (`tests/test_i1pro_margins_leave_room_for_the_letters.py` measures
# it again): the letters end at 11.26 mm, a Q at 12.45 mm. Add the clear paper
# ArgyllCMS keeps before a strip (`lcar`) and round up to the whole millimetre.
#   i1Pro 3+: 12.45 + 20 -> 33.
#   i1Pro: 11.26 + 10 -> 22. (A Q has 9.4 mm there, and only on a chart that
#   does not fill its page, whose patches and letters are larger; on a full
#   page the Q ends at 9.99 mm. 23 would cost two more sheets a second row.)
# Schema 40 brings a stored row along only while it is still the shipped
# 9 / 9 / 9 / 9.
_I1_PLAIN = {"L": 9, "R": 9, "T": 9, "B": 9}
_I1_LETTERS_TOP = {"i1Pro": 22, "i1Pro 3+": 33}


# THE CR30 AND THE SPECTROSCAN: ROOM FOR THE STRIP LETTERS (4.3.95). Until
# then neither had a row, so "Use instrument margins" filled the boxes from the
# engine's own 6 mm top, and a fresh chart at the defaults printed every strip
# letter onto the first row of patches, in both shapes (measured on screen,
# 2026-12-05_release_4394/CR30_DEFAULTS.md). The letters hang from "T" under
# "Text distance from edge", not from the top margin, so only the margin can
# keep them off the patches. Derivation (headless sweep over every paper and
# orientation below, both shapes, a chart long enough to print the letter Q,
# whose tail is the lowest ink of the alphabet): the letters' ink ends at
# 12.446 mm on the CR30 (11.26 without a Q) and 9.229 mm on the SpectroScan;
# add the 0.5 mm the engine itself keeps between letter ink and patch ink
# (`workflow.layout_engine.geometry.LABEL_INK_CLEARANCE_MM`) and round up to
# the whole millimetre: 13 and 10. Right and Bottom are the built-in values
# the boxes showed until now (`builtin_instrument_margins`; pinned by
# tests/test_cr30_spectroscan_instrument_limits.py). Schema 37 adds these
# rows to a stored table only where it has none; a row a person stored stays.
#
# LEFT IS WHAT THE ROW NUMBERS NEED, ROUNDED UP (Basti, 2026-12-06: "it is
# still fine for me"). The old Left (14.5 / 11.2) was never what the chart
# used: the engine widened it to floor + band + 1 mm for the row indicators
# (`raster.apply_row_label_geometry`), 33.411 mm on the CR30 and 30.194 mm on
# the SpectroScan on every paper and both shapes (floor 22.945 from the clip
# border, band 9.467 / 6.249 mm at the automatic size), and said so in red on
# every default Generate. The box holds one decimal, and a value just BELOW
# the raise makes "Size = auto" shrink the labels (§R8), so the row carries
# the raise rounded UP: 33.5 and 30.2. The labels keep their size, nothing is
# widened, and the patches start 0.089 mm (CR30) / 0.006 mm (SpectroScan)
# further right than before: same patch count, same .ti1/.ti2 (64-case byte
# comparison, 2026-12-05_release_4394/LIMITS95.md). SpectroScan Tabloid
# Landscape keeps 11.2: its hexagon chart is raised only to 29.347 at a
# smaller automatic size, so 30.2 would move it 0.93 mm and 29.4 would shrink
# the rectangle chart's labels; there the warning still shows.
_CR30_DESC = "CR30: room for the strip letters"
_SS_DESC = "SpectroScan: room for the strip letters"
_CR30_TOP = 13.0
_SS_TOP = 10.0
_CR30_LEFT = 33.5
_SS_LEFT = 30.2
#: The one SpectroScan row whose Left stays the built-in value (see above).
_SS_LEFT_KEPT = {"Tabloid Landscape": 11.2}


def _cr30_ss_seed_rows() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for paper, orient in _ALL_COMBOS:
        combo = f"{paper} {orient}"
        out[f"CR30|{combo}"] = {
            "L": _CR30_LEFT, "R": 6.0,
            "T": _CR30_TOP, "B": 6.0, "desc": _CR30_DESC}
        out[f"SpectroScan|{combo}"] = {
            "L": _SS_LEFT_KEPT.get(combo, _SS_LEFT), "R": 6.0,
            "T": _SS_TOP, "B": 6.0, "desc": _SS_DESC}
    return out


_MARGIN_SEED: dict[str, dict[str, Any]] = {
    **_seed_rows("i1Pro", _I1_DESC, 9, _I1_LETTERS_TOP["i1Pro"], _ALL_COMBOS),
    **{f"i1Pro|{c}": _i1_primary(c) for c in _PRIMARY_COMBOS},
    **_seed_rows("i1Pro 3+", _I1P3_DESC, 9, _I1_LETTERS_TOP["i1Pro 3+"],
                 _ALL_COMBOS),
    **{f"i1Pro 3+|{c}": dict(_I1P3_PRIMARY) for c in _PRIMARY_COMBOS},
    # Knut, #151 2026-08-14: 33 mm at the top on every page size, not 30. The
    # ColorMunki has two knobs on its underside that catch on the edge of the
    # sheet as a strip is started, so the head needs a little more paper in
    # front of the first patch than the optics alone would suggest. The bottom
    # stays at 10 mm and the sides at 6 mm (#131).
    **_seed_rows("ColorMunki", _CM_DESC, 6, 33, _ALL_COMBOS, bottom=10),
    **_cr30_ss_seed_rows(),
}


def upgrade_i1pro3_ruler_description(
    table: dict[str, dict[str, Any]]
) -> tuple[dict[str, dict[str, Any]], bool]:
    """Give every i1Pro 3+ row the XL scanning ruler's name (schema 24).

    Knut, 2026-09-17, with the strip-length limit going from 220 mm to 515 mm
    (475 mm since 4.3.131: the same ruler less the run-up):
    *"At the same time, change the description for the paper and instrument
    combinations mentioned to 'i1Pro 3+ XL scanning ruler / jig'."*

    Only rows still holding the shipped default are touched, so a description
    the user typed is left exactly as it is. `_same_margin` cannot be reused
    here: it compares the four numbers and deliberately ignores `desc`, which
    is the only field this changes.

    Pure, so the rule is unit-tested directly.

    **The strip-length limit itself needs no migration**, and that was
    measured rather than assumed: `_commit_margin_combo` stores a `ruler` key
    only when the value differs from the instrument's built-in, so an untouched
    box stores nothing and keeps tracking `default_ruler_mm`. A row that DOES
    carry `ruler` is a value the user chose and is left alone.
    """
    changed = False
    for key, row in table.items():
        if not key.startswith("i1Pro 3+|"):
            continue
        if str(row.get("desc", "")) == _I1P3_DESC_BEFORE_SCHEMA24:
            row["desc"] = _I1P3_DESC
            changed = True
    return table, changed


def upgrade_i1pro_room_for_the_letters(
    table: dict[str, dict[str, Any]]
) -> tuple[dict[str, dict[str, Any]], bool]:
    """Raise the top of the i1Pro and i1Pro 3+ rows that are still the shipped
    9 / 9 / 9 / 9 (schema 40, 4.3.131), returning ``(table, changed)``.

    Not a row whose numbers a person changed, not one that holds a strip length
    limit of its own ("ruler"), not the sheets that have the jig's margins, and
    no row is added: Preferences drops one a person emptied. Pure, so the rule
    is unit-tested directly.
    """
    changed = False
    for instr, top in _I1_LETTERS_TOP.items():
        for paper, orient in _ALL_COMBOS:
            combo = f"{paper} {orient}"
            row = table.get(f"{instr}|{combo}")
            if (combo not in _PRIMARY_COMBOS and isinstance(row, dict)
                    and "ruler" not in row and all(k in row for k in "LRTB")
                    and _same_margin(row, _I1_PLAIN)):
                row["T"] = top
                changed = True
    return table, changed


def without_room_for_the_letters(key: str, row: dict[str, Any]
                                 ) -> dict[str, Any]:
    """A shipped i1Pro row as it was before 4.3.131, for a chart of another
    instrument that is judged against it. A row a person changed stays."""
    label, _, combo = key.partition("|")
    shipped = dict(_I1_PLAIN, T=_I1_LETTERS_TOP.get(label))
    if (label in _I1_LETTERS_TOP and combo not in _PRIMARY_COMBOS
            and _same_margin(row, shipped)):
        return dict(row, T=_I1_PLAIN["T"])
    return row


def _guided_needs(label: str, combo: str) -> dict[str, float]:
    """What the instrument needs, edge by edge, where its shipped row asks for
    more (see :func:`minimums_of_a_guided_chart`); {} for the others."""
    from data.patch_db import INSTRUMENT_DEFAULT_MARGIN as page
    if label == "i1Pro":
        return {"T": _I1_LETTERS_TOP[label]}
    if label == "i1Pro 3+":
        return {"T": _I1_LETTERS_TOP[label], "R": page["p3"],
                "L": _I1_PRIMARY["L"] if combo in _PRIMARY_COMBOS
                else page["p3"]}
    if label == "CR30":
        return {"L": 13, "R": page["CR30"], "B": page["CR30"]}
    if label == "SpectroScan":
        return {"L": 11}
    return {}


def minimums_of_a_guided_chart(key: str, row: dict[str, Any]
                               ) -> dict[str, Any]:
    """The minimums a chart made in Guided is judged against, where the SHIPPED
    row asks for more than the instrument needs.

    Guided has no margin boxes and does not lay out from these rows, so ChromIQ
    marked its own charts red (review of 2026-12-27: i1Pro 3 of 9 sheets, i1Pro
    3+ 6 of 9, CR30 12 of 12, SpectroScan 11 of 11):

      i1Pro     Top: the room for the letters and the bare paper before a
                strip, as on the larger sheets (`_I1_LETTERS_TOP`), not 38
      i1Pro 3+  Top the same, not 40; Left the 26 mm clip border ArgyllCMS
                keeps, not 28, on the sheets of the ruler; Right, and Left on
                the other sheets, the 6 mm page margin
      CR30, SpectroScan   Left: room for the row numbers. The patches begin
                at 14.4 mm (hexagons 13.4) and at 11 mm; whole millimetres
                here. The row's 33.5 / 30.2 also hold a clip border, which
                Guided never draws for them. CR30: its 5 mm page margin at the
                right and bottom

    EVERYTHING ELSE IS THE ROW'S, because there the row is right: the clip of
    the ruler board (clip border off), the i1Pro's 9 mm at the right and bottom
    (its optics lose a patch 6 mm from the edge, and "-m 6" can be chosen for
    Guided in Preferences), its 19 mm at the bottom of A4 (a strip longer than
    the ruler), the ColorMunki's 33 mm (two knobs catch the edge of the sheet).
    The numbers never come from the chart itself: that would pass any chart.

    PER EDGE, A NUMBER A PERSON CHANGED IN PREFERENCES STAYS THE MINIMUM, and
    no minimum is raised. docs/dev_margin_inspector.md.
    """
    label, _, combo = key.partition("|")
    shipped = _MARGIN_SEED.get(key, {})
    out = dict(row)
    for edge, mm in _guided_needs(label, combo).items():
        try:
            if float(row[edge]) == float(shipped[edge]):
                out[edge] = min(float(row[edge]), float(mm))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def add_cr30_spectroscan_rows(
    table: dict[str, dict[str, Any]]
) -> tuple[dict[str, dict[str, Any]], bool]:
    """Give the CR30 and the SpectroScan their Instrument Limits rows (schema
    37, 4.3.95), returning ``(table, changed)``.

    Only a combination with NO row gets the seed row. A row that is there was
    stored by a person (Preferences stores no row nobody changed, review M2
    of 2026-12-04, and none was ever seeded before), so it is never
    overwritten, whatever it holds. Pure, so the rule is unit-tested directly.
    """
    changed = False
    for key, row in _cr30_ss_seed_rows().items():
        if key not in table:
            table[key] = dict(row)
            changed = True
    return table, changed


def _same_margin(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """True when two margin entries carry the same L/R/T/B values (the ``desc``
    label is ignored — only the numeric thresholds decide equality)."""
    try:
        return all(abs(float(a.get(k, 0)) - float(b.get(k, 0))) < 1e-9
                   for k in ("L", "R", "T", "B"))
    except (TypeError, ValueError):
        return False


#: What the ColorMunki rows held before schema 13, so a stored blob can be
#: upgraded without touching a value the user set themselves.
_CM_OLD_MARGINS = {"L": 6, "R": 6, "T": 24, "B": 6}
_CM_NEW_MARGINS = {"L": 6, "R": 6, "T": 30, "B": 10}

#: Schema 19 (#151): the top goes 30 → 33 mm. Both earlier defaults are listed
#: because a blob may hold either — 6/6/24/6 from before schema 13 if the user
#: has never opened Preferences since, or 6/6/30/10 from schema 13 onwards.
_CM_TOP33_OLD = (_CM_OLD_MARGINS, _CM_NEW_MARGINS)
_CM_TOP33_MARGINS = {"L": 6, "R": 6, "T": 33, "B": 10}


def upgrade_colormunki_margins(
    table: dict[str, dict[str, Any]]
) -> tuple[dict[str, dict[str, Any]], bool]:
    """Give every ColorMunki page combination 30 mm top and 10 mm bottom
    (schema 13, Knut #131), returning ``(table, changed)``.

    Only rows still holding the old 6/6/24/6 default are changed — anything the
    user adjusted in Settings is left exactly as it is. Pure, so the rule is
    unit-tested directly.
    """
    changed = False
    for key, row in list(table.items()):
        if not key.startswith("ColorMunki|"):
            continue
        if _same_margin(row, _CM_OLD_MARGINS):
            row.update(_CM_NEW_MARGINS)
            changed = True
    return table, changed


def upgrade_colormunki_top_margin_33(
    table: dict[str, dict[str, Any]]
) -> tuple[dict[str, dict[str, Any]], bool]:
    """Give every ColorMunki page combination a 33 mm top margin (schema 19,
    Knut #151), returning ``(table, changed)``.

    *"Due to two knobs underneath the colormunki, which keeps getting caught in
    the paper edge when starting a strip, the top margin instrument limit should
    be set to 33.0 mm."*

    Only rows still holding a shipped default are raised — either the pre-schema-13
    6/6/24/6 or the schema-13 6/6/30/10. A threshold the user tuned for their own
    rig is left exactly as it is, because these values are seeds to adjust, not
    physical minima.
    """
    changed = False
    for key, row in list(table.items()):
        if not key.startswith("ColorMunki|"):
            continue
        if any(_same_margin(row, old) for old in _CM_TOP33_OLD):
            row.update(_CM_TOP33_MARGINS)
            changed = True
    return table, changed


def upgrade_margin_landscape_jig(
    table: dict[str, dict[str, Any]]
) -> tuple[dict[str, dict[str, Any]], bool]:
    """Give i1Pro / i1Pro 3+ A4 & Letter *Landscape* the jig margins (schema 7,
    #125), returning ``(table, changed)``. A combo is upgraded only when it is
    absent or still equals the old plain-9 default — a customised value is kept.
    Pure (no I/O) so the rule is unit-tested directly."""
    changed = False
    for instr, primary in {"i1Pro": _I1_PRIMARY, "i1Pro 3+": _I1P3_PRIMARY}.items():
        old_plain = {"L": 9, "R": 9, "T": 9, "B": 9}
        for combo in _SCHEMA7_LANDSCAPE_COMBOS:
            key = f"{instr}|{combo}"
            cur = table.get(key)
            if cur is None or _same_margin(cur, old_plain):
                table[key] = dict(primary)
                changed = True
    return table, changed


def upgrade_margin_i1pro_tall_bottom(
    table: dict[str, dict[str, Any]]
) -> tuple[dict[str, dict[str, Any]], bool]:
    """Give i1Pro A4 Portrait / A3 Landscape the 19 mm bottom margin (schema 12,
    #130), returning ``(table, changed)``. A combo is upgraded only when it is
    absent or still equals the old jig default (:data:`_I1_PRIMARY`, bottom 9) —
    a value the user customised is kept. Pure (no I/O) so it is unit-tested
    directly."""
    changed = False
    for combo in _I1_TALLBOTTOM_COMBOS:
        key = f"i1Pro|{combo}"
        cur = table.get(key)
        if cur is None or _same_margin(cur, _I1_PRIMARY):   # _I1_PRIMARY has B=9
            table[key] = _i1_primary(combo)
            changed = True
    return table, changed


def default_margin_thresholds() -> dict[str, dict[str, Any]]:
    """A fresh copy of the seed threshold table (see :data:`_MARGIN_SEED`)."""
    import copy

    return copy.deepcopy(_MARGIN_SEED)


def parse_margin_thresholds(raw: str) -> dict[str, dict[str, Any]]:
    """Decode the stored margin-threshold JSON blob (``""`` → seed defaults)."""
    import json

    if not raw:
        return default_margin_thresholds()
    try:
        doc = json.loads(raw)
        if isinstance(doc, dict):
            return doc
    except (ValueError, TypeError):
        log.warning("Corrupt margin_thresholds blob — using seed defaults")
    return default_margin_thresholds()


def serialize_margin_thresholds(table: dict[str, dict[str, Any]]) -> str:
    import json

    return json.dumps(table, ensure_ascii=False)


def parse_compliance_overrides(raw: str) -> dict[str, dict[str, Any]]:
    """Decode the stored limit-set overrides (``""`` → none). Only the shape
    ``{set_id: {row_id: number | None}}`` survives; anything else is dropped
    with a warning rather than crashing the report."""
    import json

    if not raw:
        return {}
    try:
        doc = json.loads(raw)
    except (ValueError, TypeError):
        log.warning("Corrupt compliance_set_overrides blob, ignoring it")
        return {}
    if not isinstance(doc, dict):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for set_id, cells in doc.items():
        if not isinstance(cells, dict):
            continue
        clean: dict[str, Any] = {}
        for rid, v in cells.items():
            if v is None:
                clean[str(rid)] = None
            else:
                try:
                    clean[str(rid)] = float(v)
                except (TypeError, ValueError):
                    continue
        out[str(set_id)] = clean
    return out


def serialize_compliance_overrides(table: dict[str, dict[str, Any]]) -> str:
    import json

    return json.dumps(table, ensure_ascii=False, sort_keys=True) if table else ""


def compliance_overrides_of(settings: Any) -> dict[str, dict[str, Any]]:
    """The limit-set overrides held by ANY settings-like object (something
    with ``get``). The dialogs take fakes in tests and duck-typed stores in
    drivers, so they must not require :class:`AppSettings` itself."""
    get = getattr(settings, "get_compliance_overrides", None)
    if callable(get):
        try:
            return get() or {}
        except Exception:  # noqa: BLE001
            return {}
    try:
        return parse_compliance_overrides(str(settings.get("compliance_set_overrides", "") or ""))
    except Exception:  # noqa: BLE001
        return {}


def store_compliance_overrides(settings: Any, table: dict[str, dict[str, Any]]) -> None:
    put = getattr(settings, "set_compliance_overrides", None)
    if callable(put):
        put(table)
        return
    settings.set("compliance_set_overrides", serialize_compliance_overrides(table))


def margin_combo_key(instrument: str, paper: str, orientation: str) -> str:
    """Canonical "<instrument>|<paper> <Orientation>" threshold key."""
    paper = (paper or "").strip()
    orientation = (orientation or "").strip().capitalize()
    suffix = f" {orientation}" if orientation else ""
    return f"{instrument}|{paper}{suffix}"


# ADDING AN INSTRUMENT? Read docs/adding_an_instrument.md and work through
# docs/adding_an_instrument_checklist.md first: they list every place an
# instrument is registered (this is one of them) and how each is tested.

# Engine instrument flag → margin-threshold instrument label (matches the seed
# keys + settings_dialog._MARGIN_INSTRUMENTS).
THRESHOLD_INSTR_LABEL = {
    "i1": "i1Pro", "p3": "i1Pro 3+", "CM": "ColorMunki",
    "SS": "SpectroScan", "CR30": "CR30",
    # The i1iSis family (a Beta). NOT "i1iSis": that was the label of the
    # printtarg entry removed on 2026-11-14, and thresholds stored under it
    # must not be picked up by the new entry.
    "XRISIS": "i1iSis (Beta)",
    # The Barbieri Spectro 100xy (a Beta).
    "B100XY": "Barbieri 100xy (Beta)",
}

# Canonical sheet name keyed by sorted (short, long) mm — so any paper code
# (named, "WxH", rotated) maps to one threshold-combo paper name; orientation is
# carried separately. Mirrors ui.tabs.tab_chart._CANON_PAPER_BY_DIMS.
_CANON_PAPER_BY_DIMS = {
    (210.0, 297.0): "A4",
    (215.9, 279.4): "Letter",
    (215.9, 355.6): "Legal",
    (297.0, 420.0): "A3",
    (329.0, 483.0): "A3+",
    (420.0, 594.0): "A2",
    (279.4, 431.8): "Tabloid",
}


def canonical_paper_name(w_mm: float, h_mm: float) -> "str | None":
    """Best-effort canonical sheet name from page dimensions (mm), or None.

    Tolerant to ~2.5 mm so a measured page still matches a named size."""
    lo, hi = sorted((w_mm, h_mm))
    for (clo, chi), name in _CANON_PAPER_BY_DIMS.items():
        if abs(lo - clo) <= 2.5 and abs(hi - chi) <= 2.5:
            return name
    return None


#: THE i1iO TABLE'S ROW (a Beta; Basti, 2026-12-01): one row for every sheet
#: and piece, under a stable key that is neither the shown name (translated,
#: and "(Beta)" may go) nor a paper (challenge S1). Stored only once changed,
#: and then only the edges that differ from the built-in values
#: (`workflow.i1io.chart.base_margins_mm`), so a later change of a built-in
#: value reaches everyone who never changed that edge. Read only while the
#: i1iO table Beta is on; with it off it stays in the blob, untouched.
I1IO_LIMITS_KEY = "IO2|all"
I1IO_LIMITS_FLAG = "IO2"
#: …AND ITS ROW FOR PATCH-BY-PATCH CHARTS (Knut's check of 4.3.90, point 9): a
#: chart of hexagonal patches is read patch by patch and has no blank paper
#: before and after its strips, so it can use smaller margins than a chart
#: read in strips. Its own row, under its own stable key, used for honeycomb
#: charts only (`workflow.i1io.chart.instrument_margins_mm`); stored, like the
#: other, only once changed and only the edges that differ.
I1IO_HEX_LIMITS_KEY = "IO2hex|all"
I1IO_HEX_LIMITS_FLAG = "IO2hex"


def i1io_limits_row(table: "dict[str, dict[str, Any]] | None",
                    hexagonal: bool = False) -> "dict[str, Any]":
    """The i1iO row as Create Chart reads it: ``{"T","R","B","L","desc"}``,
    each edge the stored value or the built-in one. THE EDGES ARE THE
    LANDSCAPE CHART'S (the i1iO redesign): Top, Right, Bottom and Left as the
    preview shows the sheet and as it lies on the table, like Create Chart's
    margin boxes (`workflow.i1io.chart.base_margins_landscape_mm`).

    *hexagonal*: the row for patch-by-patch (honeycomb) charts. The strip row
    carries that row too, under "hex" (edges only), so one lookup answers for
    either shape."""
    from workflow.i1io.chart import (base_margins_hex_landscape_mm,
                                     base_margins_landscape_mm)
    t, r, b, l_ = (base_margins_hex_landscape_mm() if hexagonal
                   else base_margins_landscape_mm())
    out: dict[str, Any] = {"T": t, "R": r, "B": b, "L": l_, "desc": ""}
    stored = (table or {}).get(I1IO_HEX_LIMITS_KEY if hexagonal
                               else I1IO_LIMITS_KEY)
    if isinstance(stored, dict):
        for k in ("T", "R", "B", "L"):
            try:
                if stored.get(k) is not None:
                    out[k] = max(0.0, float(stored[k]))
            except (TypeError, ValueError):
                pass
        out["desc"] = str(stored.get("desc") or "")
    if not hexagonal:
        hx = i1io_limits_row(table, hexagonal=True)
        out["hex"] = {k: hx[k] for k in ("T", "R", "B", "L")}
    return out


def i1io_row_upright(row: "dict[str, Any] | None") -> "dict[str, Any]":
    """*row* (`i1io_limits_row`, the landscape chart's edges) in the upright
    page's words the i1iO build works in (`workflow.i1io.chart.
    instrument_margins_mm`); an edge it lacks stays absent."""
    from workflow.layout_engine.page_frame import upright_margins_of_landscape
    row = row or {}
    keys = ("T", "R", "B", "L")
    hx = row.get("hex") if isinstance(row.get("hex"), dict) else None
    if not all(k in row for k in keys):
        from workflow.i1io.chart import base_margins_landscape_mm
        base = dict(zip(keys, base_margins_landscape_mm()))
        row = {**base, **{k: row[k] for k in keys if k in row}}
    up = upright_margins_of_landscape(tuple(float(row[k]) for k in keys))
    out: "dict[str, Any]" = dict(zip(keys, (float(v) for v in up)))
    if hx is not None and all(k in hx for k in keys):
        # the patch-by-patch row (point 9 of Knut's 4.3.90 check), likewise
        hup = upright_margins_of_landscape(tuple(float(hx[k]) for k in keys))
        out["hex"] = dict(zip(keys, (float(v) for v in hup)))
    return out


def thresholds_for_combo(
    table: "dict[str, dict[str, Any]]", instrument_flag: str,
    w_mm: float, h_mm: float,
) -> "dict[str, Any] | None":
    """The margin-threshold entry for an engine instrument flag + page size, or
    None when the combo has no thresholds. Used to enforce the user's minimums
    in the layout engine (#93)."""
    if instrument_flag == I1IO_LIMITS_FLAG:
        # the i1iO's one row, whatever the sheet; none with its Beta off,
        # as before it had one (challenge S3)
        from workflow.i1io.support import i1io_enabled
        return i1io_limits_row(table) if i1io_enabled() else None
    label = THRESHOLD_INSTR_LABEL.get(instrument_flag)
    name = canonical_paper_name(w_mm, h_mm)
    if not label or not name:
        return None
    orientation = "Landscape" if w_mm > h_mm else "Portrait"
    return (table or {}).get(margin_combo_key(label, name, orientation))


# Bump when a shipped default changes in a way that must reach users who have
# the OLD default persisted. Settings → Save writes every key, so a stored
# value otherwise pins a user to the old behaviour for good.
SETTINGS_SCHEMA = 41

# key → the old default(s) it must no longer be stuck on. Only a stored value
# EQUAL to one of the old defaults is dropped (so it falls through to the new
# one); a value the user deliberately chose is never touched.
# The measurement-sound choices come from the sound layer itself, so a default
# can only ever be changed in one place (#148).
def _seed_sound_defaults() -> None:
    from core.sound import ALL_EVENTS, DEFAULT_CHOICE, OFF
    for _event in ALL_EVENTS:
        DEFAULTS[f"sound_choice_{_event}"] = DEFAULT_CHOICE.get(_event, OFF)


_seed_sound_defaults()


def report_title_default(key: str) -> str:
    """The report title prefix Preferences starts from, in the UI language.

    Round B before beta 37, H5: the defaults were stored and printed in
    English, so every German report was headed "Measurement Report -
    Verification of Profile". The STORED default stays the English source
    string (that is what "the user has not changed it" is measured against);
    this is what the window shows and the report prints for it.
    """
    from core.i18n import tr
    if key == "report_title_profiling":
        return tr("Measurement Report - Profiling of Printer")
    if key == "report_title_verification":
        return tr("Measurement Report - Verification of Profile")
    if key == "report_title_calibration":
        return tr("Measurement Report - Calibration of Printer")
    return str(DEFAULTS.get(key, ""))


def report_title_prefix(settings, key: str) -> str:
    """The prefix a report is titled with: the user's own as typed, or, while
    it is still the shipped default (or empty), that default translated."""
    stored = str(settings.get(key, DEFAULTS.get(key, "")) or "").strip()
    if not stored or stored == str(DEFAULTS.get(key, "")).strip():
        return report_title_default(key)
    return stored


def report_title_to_store(key: str, typed: str) -> str:
    """What Preferences writes for a typed prefix: the English default when
    the box holds the default in either language, so a German user who never
    touched it still has "the default" stored, and the text as typed
    otherwise."""
    typed = (typed or "").strip()
    if not typed or typed == report_title_default(key).strip():
        return str(DEFAULTS.get(key, ""))
    return typed


_SUPERSEDED_DEFAULTS: dict[str, tuple[float, ...]] = {
    # #119: the old pair (0.30 + a hard-coded 7 boxes) could not detect a grid
    # with one corner pulled in — at 0.30 a pulled corner leaves 0 flagged
    # boxes on a Wolf Faust. Anyone who had ever pressed Save in Settings had
    # 0.30 persisted and would never have received the fix.
    "scanner_flank_limit": (0.30,),
    # schema 2 (#119, Knut's beta.3 test): 3 sensing cells in a row still let
    # a long narrow grey speck (his D20) flag an aligned grid; 5 was his
    # measured clean value, 6 the default with buffer. schema 4: Knut moved
    # the default to 8 for extra buffer alongside the 85 % sensing grid.
    "scanner_flank_min_cells": (3, 6),
    # schema 2 raised the floor to 0.87; schema 5 settles it at 0.85 (Knut's
    # final number for GA) — stored echoes of either shipped default fall
    # through, a deliberately chosen value survives.
    "scanner_check_agreement": (0.85, 0.87),
    # schema 3 (#119, Knut's beta.4 test): with the straight-run cell rule an
    # aligned scan leaves at most 1 edge-flagged patch, so 2 warns earlier
    # without false alarms (his preference after testing).
    "scanner_flank_min_boxes": (3,),
    # schema 9: the patch-read warning floor default moved 20 → 50 ΔE (Nelson's
    # value — with the adaptive per-strip outlier test, 20 still lit up too many
    # legitimately-vivid patches on a scanner/print workflow). A stored echo of
    # the old 20 default falls through to 50; a value the user chose is kept.
    # (Schema 25 split the key in two; a dropped echo then means both new
    # defaults, see _migrate_patch_warn_two_limits.)
    "patch_read_warn_de": (20.0,),
    # schema 26 (beta 11, Knut #182 5983470377 answer 2): the limit for a
    # chart made from a profile moved 30 → 20. A stored echo of 30 (Save in
    # Preferences writes every key) falls through to 20; a value the user
    # chose is kept.
    "patch_read_warn_de_accurate": (30.0,),
    # schema 29 (beta 17, Knut #182 6070058549): the Patch error limit of
    # verification charts moved 10 -> 5. A stored echo of 10 falls through
    # to 5; a value the user chose is kept.
    "patch_read_warn_de_prediction": (10.0,),
    # schema 39 (4.3.126): the expected colours of these charts are adapted from
    # D65 to D50, and 92 is as strict on them as 95 was before. A stored echo of
    # 95 falls through to 92; any other value is the user's and is kept.
    "patch_read_warn_de_estimated": (95.0,),
    "patch_read_warn_de_calibration": (95.0,),
    # schema 15 (#130, Knut 2026-07-29): the minimum readings per patch were
    # re-derived alongside the new per-instrument strip lengths. A stored echo
    # of a shipped default falls through to the new one; a number the user
    # chose themselves survives untouched. (The ColorMunki's earlier 30 → 23
    # step is handled by _migrate_colormunki_min_samples, which names it in the
    # log; 23 → 20 is just another superseded default.)
    "pace_min_samples_i1pro3":     (30,),
    "pace_min_samples_i1pro3plus": (60,),
    "pace_min_samples_colormunki": (23,),
}

#: The schema at which each superseded default above last changed (beta 16
#: final). migrate() runs on EVERY schema bump, and a value stored at or after
#: that schema is the user's own choice, not an echo: without this, the
#: schema 28 bump dropped a deliberately chosen 30 for the profile-made-chart
#: limit (schema 26) and every other value listed here.
_SUPERSEDED_SCHEMA: dict[str, int] = {
    "scanner_flank_limit": 2,
    "scanner_flank_min_cells": 4,
    "scanner_check_agreement": 5,
    "scanner_flank_min_boxes": 3,
    "patch_read_warn_de": 9,
    "patch_read_warn_de_accurate": 26,
    "patch_read_warn_de_prediction": 29,
    "patch_read_warn_de_estimated": 39,
    "patch_read_warn_de_calibration": 39,
    "pace_min_samples_i1pro3": 15,
    "pace_min_samples_i1pro3plus": 15,
    "pace_min_samples_colormunki": 15,
}

# Keys removed outright — replaced by a new setting, so any stored value is
# obsolete regardless of what it was.
_OBSOLETE_KEYS: tuple[str, ...] = (
    # schema 6: the boolean "most accurate gamut mapping" toggle became the
    # gammap_mode picker ("fast" / "argyll"); everyone defaults to "fast".
    "gammap_exact_geometry",
    # schema 15 (#130, Knut 2026-07-29): the one strip length shared by every
    # instrument became a per-instrument "Patches per strip" box
    # (pace_estimate_patches_<model>), so whatever was stored for the common
    # box is obsolete regardless of its value.
    "pace_estimate_patches",
)


#: Point ChromIQ's settings at a file of your own instead of the real store.
#:
#: THIS EXISTS TO PROTECT THE USER'S OWN SETTINGS. Scripts that drive the app
#: on screen construct a real `AppSettings`, which is the real preferences
#: store — so a driver that sets an output path, or merely resizes the window,
#: writes it into the settings the person uses every day. That has happened
#: repeatedly, and the damage is quiet: one run left `custom_output_path`
#: pointing at a temp folder that was later swept, so ChromIQ looked for every
#: project in a directory that no longer existed and simply found nothing.
#:
#: Backing the file up first is not enough, and that is the lesson worth
#: keeping: three separate runs reported "no drift" by comparing the file with
#: a backup that ALREADY held the bad value. A driver cannot verify what it has
#: broken with a checksum of the breakage.
#:
#: So: set `CHROMIQ_SETTINGS_FILE=/some/scratch.ini` and the app physically
#: cannot reach the real store. Unset, nothing changes.
SETTINGS_FILE_ENV = "CHROMIQ_SETTINGS_FILE"


class AppSettings:
    def __init__(self) -> None:
        import os
        sandbox = os.environ.get(SETTINGS_FILE_ENV, "").strip()
        if sandbox:
            # The FORMAT comes from Qt itself, not from the module-level
            # `QSettings` name: `tests/conftest.py` replaces that name with a
            # function to sandbox the suite, and a function has no `.Format`.
            # The name is still what is CALLED, so that sandbox keeps working.
            from PyQt6.QtCore import QSettings as _QtSettings
            self._qs = QSettings(sandbox, _QtSettings.Format.IniFormat)
            log.warning("Settings SANDBOXED to %s (%s is set) — the real "
                        "preferences are untouched", sandbox, SETTINGS_FILE_ENV)
        else:
            self._qs = QSettings("ChromIQ", "ChromIQ")
        log.debug("Settings loaded from %s", self._qs.fileName())

    def migrate(self) -> list[str]:
        """One-time cleanup of persisted values that merely echo a superseded
        default. Returns the keys dropped. Call once at startup."""
        stored_schema = int(self._qs.value("settings_schema", 0) or 0)
        if stored_schema >= SETTINGS_SCHEMA:
            return []
        dropped = []
        for key, olds in _SUPERSEDED_DEFAULTS.items():
            if stored_schema >= _SUPERSEDED_SCHEMA.get(key, 0) > 0:
                continue        # stored after its step: the user's own value
            raw = self._qs.value(key, None)
            if raw is None:
                continue
            try:
                if any(abs(float(raw) - old) < 1e-9 for old in olds):
                    self._qs.remove(key)
                    dropped.append(key)
            except (TypeError, ValueError):
                continue
        for key in _OBSOLETE_KEYS:
            if self._qs.value(key, None) is not None:
                self._qs.remove(key)
                dropped.append(key)
        if stored_schema < 7 and self._migrate_margin_landscape_jig():
            dropped.append("margin_thresholds[A4/Letter Landscape jig]")
        if stored_schema < 12 and self._migrate_margin_i1pro_tall_bottom():
            dropped.append("margin_thresholds[i1Pro A4 Portrait/A3 Landscape bottom→19mm]")
        if stored_schema < 13 and self._migrate_colormunki_margins():
            dropped.append("margin_thresholds[ColorMunki top→30mm, bottom→10mm]")
        if stored_schema < 19 and self._migrate_colormunki_top_margin_33():
            dropped.append("margin_thresholds[ColorMunki top→33mm]")
        if stored_schema < 24 and self._migrate_i1pro3_ruler_description():
            dropped.append("margin_thresholds[i1Pro 3+ → XL scanning ruler]")
        for _k in (self._migrate_sound_defaults() if stored_schema < 20 else []):
            dropped.append(_k)
        for _k in (self._migrate_helper_marker_sizes() if stored_schema < 21 else []):
            dropped.append(_k)
        if stored_schema < 14 and self._migrate_colormunki_min_samples():
            dropped.append("pace_min_samples_colormunki (30 → 23)")
        if stored_schema < 25 and self._migrate_patch_warn_two_limits():
            dropped.append("patch_read_warn_de (now two limits: estimated / "
                           "accurate expected colours)")
        if stored_schema < 10 and self._migrate_save_report_default():
            dropped.append("save_measurement_report (now on by default)")
        if stored_schema < 11 and self._migrate_chartread_engine_default():
            dropped.append("chartread_engine (ChromIQ engine now the default)")
        if stored_schema < 18 and self._migrate_layout_engine_default():
            dropped.append("use_chromiq_layout_engine (ChromIQ layout engine "
                           "now the Manual default)")
        if stored_schema < 16 and self._migrate_restore_last_tab_default():
            dropped.append("restore_last_tab (now off by default)")
        if stored_schema < 22 and self._migrate_factory_project_name():
            dropped.append("chart_target_name (no invented project name on a "
                           "fresh start)")
        if stored_schema < 23 and self._migrate_report_thresholds_to_sets():
            dropped.append("report_pass_threshold_avg/max (now limit sets; a "
                           "changed pair lives on in compliance_set_overrides)")
        # Every step runs only when coming from below its OWN schema (beta 16
        # final): migrate() runs on every bump, and a value stored after a
        # step ran is the user's choice. The schema 28 bump otherwise reset a
        # schema-27 user's "Restore last active tab", ArgyllCMS chart reading,
        # report saving off, printtarg layout and their buffer pair.
        if stored_schema < 27 and self._migrate_neighbour_buffer_pair():
            dropped.append("patch_neighbour_buffer_de (a changed buffer now "
                           "also applies to pre-conditioning-profile charts)")
        if stored_schema < 29:
            for _k in self._migrate_misread_parameters():
                dropped.append(_k)
        if stored_schema < 28 and self._migrate_pdf_print_fallback_default():
            dropped.append("pdf_print_fallback (the exact-size PDF is now on "
                           "by default for ChromIQ's own lp printing)")
        if stored_schema < 30 and self._migrate_safenet_default():
            dropped.append("misalign_safenet (the misaligned-strip warning is "
                           "now on by default)")
        if stored_schema < 31 and self._migrate_windows_print_dialog():
            dropped.append("use_native_print_dialog (Windows: a value stored "
                           "while it was forced on; the dialog stays the "
                           "default)")
        if stored_schema < 32 and self._migrate_engine_single_switch():
            dropped.append("gammap_mode (the Fast / Bit-exact / Maximum "
                           "accuracy picker is gone; the profile engine is "
                           "one switch)")
        if stored_schema < 33 and self._migrate_black_depth_to_build_profile():
            dropped.append("profile_engine_black_depth (\"Darkest black\" is "
                           "a Build Profile option now; a Deepest choice is "
                           "carried into its saved default)")
        # A value WRITTEN, not dropped: logged on its own line (4.3.34 review
        # nit: it was listed under "dropped stale defaults").
        written = []
        if stored_schema < 34 and self._migrate_lights_signals_keep_4333():
            written.append("i1pro2_lights_signals = false (the lights Beta was "
                           "already on: kept as in 4.3.33, ready light only)")
        if stored_schema < 35 and self._migrate_dual_scan_mode_keep_4353():
            written.append("i1pro2_dual_scan_mode = always (the dual scan was "
                           "already on: kept as in 4.3.53, every strip twice)")
        if stored_schema < 36 and self._migrate_i1pro2_lamp_wait():
            written.append("i1pro2_lamp_off_s = the stored i1pro_lamp_off_s (a value "
                           "other than the old default 1.5: kept for the i1Pro 2 too)")
        if stored_schema < 37 and self._migrate_cr30_spectroscan_rows():
            written.append("margin_thresholds: CR30 (top 13, left 33.5 mm) and "
                           "SpectroScan (top 10, left 30.2 mm) rows added where "
                           "none was stored")
        if stored_schema < 40 and self._migrate_i1pro_room_for_the_letters():
            written.append(f"margin_thresholds: Top {_I1_LETTERS_TOP['i1Pro']} "
                           f"mm (i1Pro) and {_I1_LETTERS_TOP['i1Pro 3+']} mm "
                           "(i1Pro 3+) in the rows that were still 9 / 9 / 9 / 9")
        if stored_schema < 41:
            # after the schema 35 step above, which may write "always"
            _dual = self._migrate_dual_scan_one_setting()
            if _dual:
                written.append(f"i1pro2_dual_scan = {_dual} (the i1Pro 2 dual scan "
                               "has one setting of its own in Preferences > "
                               "Measurement; the two Beta keys are kept)")
        if stored_schema < 38 and self._migrate_one_camera_beta():
            written.append("camera_profiles_beta = true (one of the three "
                           "camera Betas it replaces was on; they are one "
                           "switch since 4.3.108)")
        self._qs.setValue("settings_schema", SETTINGS_SCHEMA)
        if dropped:
            log.info("Settings migrated to schema %d; dropped stale defaults: %s",
                     SETTINGS_SCHEMA, ", ".join(dropped))
        if written:
            log.info("Settings migrated to schema %d; written: %s",
                     SETTINGS_SCHEMA, ", ".join(written))
        return dropped

    def _migrate_one_camera_beta(self) -> bool:
        """schema 38 (4.3.108, Basti 2026-12-14): the three camera Betas
        ("Frame for camera photos", "DCP camera profiles", "Printer profile
        measured with a camera") are ONE switch, "Camera profiles"
        (`workflow.camera_beta`). It starts ON where any of the three was on;
        otherwise nothing is written (off is its default). The three old keys
        are read here, once, and left where they are. A store that already
        holds the new key keeps it. True when it wrote."""
        from workflow.camera_beta import OLD_SETTINGS, SETTING, was_on_before
        if self._qs.value(SETTING, None) is not None:
            return False
        raw = {k: self._qs.value(k, None) for k in OLD_SETTINGS}
        if not was_on_before(raw):
            return False
        self._qs.setValue(SETTING, True)
        return True

    def _migrate_i1pro2_lamp_wait(self) -> bool:
        """schema 36 (after 4.3.54, the owner's decision of 2026-11-21): the
        i1Pro 2 gets its own lamp wait (default 1.10 s); the one field until
        then served both. A stored value other than 1.5 (the old default) was
        somebody's choice and is copied to the i1Pro 2's field; a stored 1.5
        is the old default (Preferences writes every field when it is closed
        with OK), so the i1Pro 2 then gets its new default. Nothing stored:
        nothing to do. Runs once (schema step). True when it wrote."""
        if self._qs.value(_WAITS.I1PRO2_LAMP_OFF.key, None) is not None:
            return False
        raw = self._qs.value(_WAITS.LAMP_OFF.key, None)
        if raw is None:
            return False
        try:
            v = float(raw)
        except (TypeError, ValueError):
            return False
        # the shared field's default (the i1Pro's, which stays) = the old default
        if abs(v - _WAITS.LAMP_OFF.default_s) < 1e-9:
            return False
        self._qs.setValue(_WAITS.I1PRO2_LAMP_OFF.key, v)
        return True

    def _migrate_dual_scan_one_setting(self) -> str:
        """schema 41 (the owner's decision of 2026-12-27): the i1Pro 2
        dual scan leaves Beta and gets one setting of its own. "always" is
        taken over only where both Beta switches were on and "always" was
        chosen; everybody else gets the default, "only when M1 or M2 is
        chosen" (`workflow.dual_scan.session.migrated_choice`). The i1Pro 3
        Beta's key and the dual scan's two old keys are left as they are. A
        store that already holds the new key keeps it. Returns what it wrote,
        "" for nothing (the default needs no key)."""
        from workflow.dual_scan import session as _ds
        if self._qs.value(_ds.SETTING, None) is not None:
            return ""
        new = _ds.migrated_choice(
            self._qs.value("i1pro3_conditions_beta", None),
            self._qs.value(_ds.OLD_SETTING, None),
            self._qs.value(_ds.OLD_MODE_SETTING, None))
        if new == _ds.DEFAULT_CHOICE:
            return ""
        self._qs.setValue(_ds.SETTING, new)
        return new

    def _migrate_dual_scan_mode_keep_4353(self) -> bool:
        """schema 35 (4.3.54, 2026-11-20): the i1Pro 2 dual scan gained "when
        the dual scan runs", whose default is "only for M1 or M2" (M0 chosen
        = the ordinary single scan). A store whose dual scan was already
        switched on must not start reading strips once without its owner
        choosing that: for it "always" is written, exactly 4.3.53. Anyone
        else gets the default. Runs once (schema step), so it is decided at
        the first start of 4.3.54 and never again. True when it wrote."""
        if self._qs.value("i1pro2_dual_scan_mode", None) is not None:
            return False
        raw = self._qs.value("i1pro2_dual_scan_beta", None)
        is_true = raw is True or (isinstance(raw, str)
                                  and raw.strip().lower() in ("true", "1", "yes"))
        if not is_true:
            return False
        self._qs.setValue("i1pro2_dual_scan_mode", "always")
        return True

    def _migrate_lights_signals_keep_4333(self) -> bool:
        """schema 34 (2026-11-13): the i1Pro 2 lights Beta gained "what the
        lights show", whose default is the result signals. A 4.3.33 user who
        had already switched the Beta option on must not see different lights
        after an update without choosing them: for him "ready light only" is
        written, exactly 4.3.33. Anyone else gets the default the first time
        they switch the option on. Runs once (schema step), so a later absent
        key is never mistaken for an upgrade. Returns True when it wrote."""
        if self._qs.value("i1pro2_lights_signals", None) is not None:
            return False
        raw = self._qs.value("i1pro2_lights_beta", None)
        is_true = raw is True or (isinstance(raw, str)
                                  and raw.strip().lower() in ("true", "1", "yes"))
        if not is_true:
            return False
        self._qs.setValue("i1pro2_lights_signals", False)
        return True

    def _migrate_black_depth_to_build_profile(self) -> bool:
        """schema 33: "Darkest black" moves from Preferences > Beta into the
        Build Profile tab (Manual, an engine-only row; Basti, 2026-11-12).

        Until now it was ONE global preference, "profile_engine_black_depth"
        ("neutral", the default, or "deepest"), that every engine build read.
        Now each target keeps its own choice (``profile_settings
        ["black_depth"]``), with a saved default
        ("manual2_colprof_black_depth") and presets, like "Keep the original
        hue". The rule, whatever the engine switch says (the old value was
        kept with the switch off too, and applied the day it went on):

        * stored "deepest" (any case, any spaces): the saved Build Profile
          default becomes Deepest (unless one is already stored), so a new
          target starts with Deepest as before; and
          "manual2_colprof_black_depth_older_targets" = "deepest", which a
          target stored before this version (its settings carry no
          "black_depth") reads until the user changes it there;
        * stored "neutral", any other value, or nothing: nothing is written,
          and Neutral is what every target, new or old, reads;
        * the old key is removed either way (Preferences no longer writes it).

        A preset never held the value, so a preset from before loads as
        Neutral, like a preset saved with the engine off. Returns True when
        anything on disk changed."""
        raw = self._qs.value("profile_engine_black_depth", None)
        if raw is None:
            return False
        self._qs.remove("profile_engine_black_depth")
        if str(raw).strip().lower() == "deepest":
            if self._qs.value("manual2_colprof_black_depth", None) is None:
                self._qs.setValue("manual2_colprof_black_depth", "deepest")
            self._qs.setValue("manual2_colprof_black_depth_older_targets",
                              "deepest")
        return True

    def _migrate_engine_single_switch(self) -> bool:
        """schema 32: the profile engine is ONE switch.

        Until now Preferences > Beta held a tick box ("profile_engine_beta")
        and, beside it, a Fast / Bit-exact / Maximum accuracy picker
        ("gammap_mode"). Only Maximum accuracy remains, so the picker is
        gone and the switch alone decides.

        * The switch stays ON only for someone who had the engine ticked AND
          had explicitly chosen Maximum accuracy: that is the build they get
          now, so nothing changes for them.
        * Everyone else ends with the switch OFF, which is stock colprof:
          Fast and Bit-exact no longer exist, and silently moving their users
          onto a different, slower builder would not be what they chose.
        * A stored "accurate" with the engine NOT ticked stays off. The
          Preferences window writes every key when it is saved, so that value
          is on disk for people who never switched the engine on.

        The stored "gammap_mode" is removed either way. Returns True when
        anything on disk changed."""
        raw_mode = self._qs.value("gammap_mode", None)
        raw_on = self._qs.value("profile_engine_beta", None)
        was_on = (raw_on is True
                  or str(raw_on).strip().lower() in ("true", "1", "yes"))
        changed = False
        if raw_mode is not None:
            self._qs.remove("gammap_mode")
            changed = True
        if was_on and str(raw_mode or "").strip().lower() != "accurate":
            self._qs.setValue("profile_engine_beta", False)
            changed = True
        return changed

    def _migrate_report_thresholds_to_sets(self) -> bool:
        """schema 23 (#182): the two Measurement Report thresholds become
        per-row limits in named limit sets.

        The old "average" number judged the three average rows and the old
        "maximum" the two maximum rows. A stored value that merely echoes the
        factory 2.0 / 3.0 is dropped and the user follows the ChromIQ default
        set exactly as before. A value the user MOVED is written as an
        override on the ChromIQ default set, per value (a user who moved only
        the average must not get a pointless maximum override), so every
        verdict they see tomorrow is the one they saw yesterday. The two old
        keys are then removed, and this runs once: Settings → Save writes
        every key, so leaving them would re-create them for ever.
        """
        raw_avg = self._qs.value("report_pass_threshold_avg", None)
        raw_max = self._qs.value("report_pass_threshold_max", None)
        if raw_avg is None and raw_max is None:
            return False
        from workflow.compliance_sets import OLD_AVG_ROWS, OLD_MAX_ROWS

        def _num(raw):
            try:
                return float(str(raw).replace(",", "."))
            except (TypeError, ValueError):
                return None

        changed: dict[str, Any] = {}
        avg, mx = _num(raw_avg), _num(raw_max)
        if avg is not None and avg > 0 and abs(avg - 2.0) > 1e-9:
            changed.update({r: avg for r in OLD_AVG_ROWS})
        if mx is not None and mx > 0 and abs(mx - 3.0) > 1e-9:
            changed.update({r: mx for r in OLD_MAX_ROWS})
        if changed:
            table = parse_compliance_overrides(
                str(self._qs.value("compliance_set_overrides", "") or ""))
            table.setdefault("chromiq_default", {}).update(changed)
            self._qs.setValue("compliance_set_overrides",
                              serialize_compliance_overrides(table))
        self._qs.remove("report_pass_threshold_avg")
        self._qs.remove("report_pass_threshold_max")
        return True

    def _migrate_factory_project_name(self) -> bool:
        """schema 22: "Printer profile project name" starts EMPTY.

        Basti, #164 Q15: on a fresh install the field was pre-filled with the
        factory name "ChromIQ Test Chart", so the line below it read
        *"Location being edited: …/ChromIQ-Test-Chart/runs/run1/"* — a path
        into a project that does not exist, directly under the sentence telling
        you to open one. The location line itself is right (it answers as soon
        as a name is known, which is exactly when it is most useful); the
        pre-filled name was the fault.

        Existing installs carry that string in QSettings, so drop it — but ONLY
        when it is the factory value. A user who deliberately named a project
        "ChromIQ Test Chart" never had it persisted in the first place (the
        name is not saved by design), so nothing a user chose is lost here.
        """
        raw = self._qs.value("chart_target_name", None)
        if raw is None or str(raw).strip() != "ChromIQ Test Chart":
            return False
        self._qs.remove("chart_target_name")
        return True

    def _migrate_save_report_default(self) -> bool:
        """schema 10: saving a measurement report after each measurement is now on
        by default. A stored echo of the old ``False`` default is dropped so it
        resolves to the new ``True``; an explicit ``True`` is already correct.
        (Booleans persist as the string "false", which the float-based
        _SUPERSEDED_DEFAULTS can't match, so this handles it directly.)"""
        raw = self._qs.value("save_measurement_report", None)
        if raw is None:
            return False
        is_true = raw is True or (isinstance(raw, str)
                                  and raw.strip().lower() in ("true", "1", "yes"))
        if not is_true:
            self._qs.remove("save_measurement_report")
            return True
        return False

    def _migrate_restore_last_tab_default(self) -> bool:
        """schema 16 (#130, Knut 2026-07-29): reopening on the last-used tab is
        now OFF by default — *"When starting fresh, it should always start in
        first tab."*

        Preferences → Save writes every key, so anyone who has opened that
        dialog carries a stored ``True`` that is only an echo of the old
        default; that echo is dropped so it resolves to the new value. The
        limitation is the same as every other default change here: a ``True``
        the user chose deliberately is indistinguishable from the echo and is
        dropped too, so anyone who wants the old behaviour ticks the box again —
        which is why the box is still there.
        """
        raw = self._qs.value("restore_last_tab", None)
        if raw is None:
            return False
        is_true = raw is True or (isinstance(raw, str)
                                  and raw.strip().lower() in ("true", "1", "yes"))
        if is_true:
            self._qs.remove("restore_last_tab")
            return True
        return False

    def _migrate_chartread_engine_default(self) -> bool:
        """schema 11 (v3.14.0): the ChromIQ chart-reading engine (#126) is now the
        default. A stored echo of the old ``"argyll"`` default is dropped so it
        resolves to the new ``"chromiq"``; any other stored value (an explicit
        choice) is left untouched. Runtime still falls back to argyll when the
        helper binary is missing."""
        raw = self._qs.value("chartread_engine", None)
        if isinstance(raw, str) and raw.strip().lower() == "argyll":
            self._qs.remove("chartread_engine")
            return True
        return False

    def _migrate_layout_engine_default(self) -> bool:
        """schema 18 (4.0.0, Knut): the ChromIQ layout engine is now the
        Manual default too (Guided has used it all along). A stored echo of
        the old ``False`` default is dropped so it resolves to the new
        ``True``; anything else stays. Charts that exist keep the layout
        recipe recorded in their own file, so nothing already built changes.
        QSettings stores booleans differently per backend — native bool on
        the macOS plist, the strings "false"/"true" in INI — so both spellings
        of the old default are recognised."""
        raw = self._qs.value("use_chromiq_layout_engine", None)
        if raw is None:
            return False
        if raw is False or (isinstance(raw, str)
                            and raw.strip().lower() == "false"):
            self._qs.remove("use_chromiq_layout_engine")
            return True
        return False

    def _migrate_pdf_print_fallback_default(self) -> bool:
        """schema 28 (beta 16, Basti 2026-10-09): ChromIQ's own lp printing
        sends the exact-size PDF by default instead of a TIFF that macOS shrinks
        into the printable area.

        HOW A DELIBERATE "OFF" WOULD BE TOLD, AND WHY NONE CAN BE: the box has
        defaulted to OFF since it was added (June 2026, 221e04085), and
        Preferences → OK writes every key, so a stored ``False`` is what anyone
        gets who ever pressed OK, whether or not they looked at the box. Leaving
        it OFF was never an act, and nothing else records one (there is no
        "changed by the user" marker, and ``use_native_print_dialog`` says only
        which route is used, not what was thought of this box). So every stored
        ``False`` is treated as the echo of the old default and dropped, which
        resolves to the new ``True`` (Basti's standing ruling for better
        defaults: "our user base is not very big at the moment so i want the
        better default"). A stored ``True`` was a choice and is already right.
        From schema 28 on a stored ``False`` is respected: this runs once.

        Only this key moves. ``use_native_print_dialog`` and its default (the
        macOS print dialog, the default route on macOS and Windows) are not
        touched, and on the dialog route this key has no effect at all."""
        raw = self._qs.value("pdf_print_fallback", None)
        if raw is None:
            return False
        is_true = raw is True or (isinstance(raw, str)
                                  and raw.strip().lower() in ("true", "1", "yes"))
        if is_true:
            return False
        self._qs.remove("pdf_print_fallback")
        return True

    def _migrate_windows_print_dialog(self) -> bool:
        """schema 31 (4.3.8, #205): Windows honours "use_native_print_dialog"
        for the first time. Until now ``get`` forced it True there, so a value
        stored before this schema was never a choice on Windows: Preferences
        showed no box, and no other window writes the key. A stored ``False``
        (a settings file carried over, a script) would silently switch an
        upgrading user to ChromIQ's own route, so it is dropped and resolves
        to the default, the Windows dialog. A stored ``True`` already is.
        Not on macOS, where the box has always been the user's. Removed
        directly, so "print_dialog_setting_changes" does not count it as a
        switch."""
        if not is_windows():
            return False
        raw = self._qs.value("use_native_print_dialog", None)
        if raw is None:
            return False
        is_true = raw is True or (isinstance(raw, str)
                                  and raw.strip().lower() in ("true", "1", "yes"))
        if is_true:
            return False
        self._qs.remove("use_native_print_dialog")
        return True

    def _migrate_safenet_default(self) -> bool:
        """schema 30 (4.3.5 beta 8, Basti on #210): "Warn me if a strip looks
        misaligned" is on by default.

        The same reasoning as schema 28 (pdf_print_fallback): the box defaulted
        to OFF since #50 and Preferences → OK writes every key, so a stored
        ``False`` is what anyone gets who ever pressed OK, and until #210 the
        check could not fire on a real print anyway, so nobody had a reason to
        choose it off. Every stored ``False`` is the echo of the old default and
        is dropped; a stored ``True`` was a choice and is already right. From
        schema 30 on a stored ``False`` is respected: this runs once.

        It is a Preferences setting, global by docs/design/per_target_settings.md
        §1.1, so no run or target stores it and nothing per target moves."""
        raw = self._qs.value("misalign_safenet", None)
        if raw is None:
            return False
        is_true = raw is True or (isinstance(raw, str)
                                  and raw.strip().lower() in ("true", "1", "yes"))
        if is_true:
            return False
        self._qs.remove("misalign_safenet")
        return True

    def _migrate_misread_parameters(self) -> list[str]:
        """schema 29 (beta 17, #182, Knut 6082015002, 6084176226 and
        6085694445): the misread tests' parameters become one table, one value
        per chart type (``workflow/misread_settings.py``). Runs only for
        settings stored before schema 29, like every step since beta 16.

        Carried over, where an old value corresponds to a new one (a value
        that merely echoes an old default is not a choice: Preferences ▸ OK
        writes every key):

        * **The strip test** ("patch_warn_outlier_fence"): one switch ruled
          every chart but a verification judged against its profile, where
          it was always off. A user who switched it OFF keeps it off for
          profiling charts (both kinds) and calibration charts; the new
          verification box starts at its default, off. A stored "on" was the
          default. The old key is removed.
        * **The neighbour check's "buffers"** ("patch_neighbour_buffer_de",
          "patch_neighbour_buffer_de_accurate") become the Neighbour limit of
          profiling charts with estimated colours and of those made with a
          pre-conditioning profile, when changed from their defaults 10 and
          5. They measured something else (how much further apart the
          readings were than the expected colours), but they were the one
          number a user turned to make the check stricter or looser, so a
          user's number stays where it was. Verification and calibration
          charts were never judged by it: their limits start at the
          defaults. The old keys are removed.
        * **The Patch error limit of calibration charts** is new: until now a
          calibration chart took the limit of charts with estimated colours,
          so a user who changed that one gets the same number for
          calibration charts.

        A value already in a new key is never overwritten. The verification
        limit's default 10 -> 5 is a superseded default
        (``_SUPERSEDED_DEFAULTS``)."""
        from workflow import misread_settings as MS
        done: list[str] = []

        def _num(raw):
            try:
                return float(str(raw).replace(",", "."))
            except (TypeError, ValueError):
                return None

        def _is_false(raw) -> bool:
            return raw is False or (isinstance(raw, str)
                                    and raw.strip().lower() in ("false", "0",
                                                                "no"))

        raw = self._qs.value(MS.OLD_STRIP_TEST_KEY, None)
        if raw is not None:
            if _is_false(raw):
                for kind in (MS.ESTIMATED, MS.ACCURATE, MS.CALIBRATION):
                    key = MS.STRIP_TEST_KEYS[kind]
                    if self._qs.value(key, None) is None:
                        self._qs.setValue(key, False)
                done.append("patch_warn_outlier_fence (off: the strip test "
                            "stays off on profiling and calibration charts)")
            else:
                done.append("patch_warn_outlier_fence (now one box per "
                            "chart type)")
            self._qs.remove(MS.OLD_STRIP_TEST_KEY)
        for kind, old_key in MS.OLD_NEIGHBOUR_KEYS.items():
            raw = self._qs.value(old_key, None)
            if raw is None:
                continue
            val = _num(raw)
            new_key = MS.NEIGHBOUR_LIMIT_KEYS[kind]
            if (val is not None
                    and abs(val - MS.OLD_NEIGHBOUR_DEFAULTS[kind]) > 1e-9
                    and self._qs.value(new_key, None) is None):
                lo, hi = MS.NEIGHBOUR_LIMIT_RANGE
                self._qs.setValue(new_key, min(hi, max(lo, val)))
                done.append(f"{old_key} -> {new_key} ({val:g})")
            else:
                done.append(f"{old_key} (now {new_key})")
            self._qs.remove(old_key)
        raw = self._qs.value(MS.PATCH_ERROR_LIMIT_KEYS[MS.ESTIMATED], None)
        cal_key = MS.PATCH_ERROR_LIMIT_KEYS[MS.CALIBRATION]
        val = _num(raw) if raw is not None else None
        if (val is not None
                and abs(val - MS.PATCH_ERROR_LIMIT_DEFAULTS[MS.ESTIMATED]) > 1e-9
                and self._qs.value(cal_key, None) is None):
            self._qs.setValue(cal_key, val)
            done.append(f"{cal_key} ({val:g}, from the limit of charts with "
                        "estimated colours)")
        return done

    def _migrate_neighbour_buffer_pair(self) -> bool:
        """schema 27 (beta 15, k43, Knut #182 6059912998 answer 6): the
        neighbour check's one buffer became two, "patch_neighbour_buffer_de"
        for charts with estimated colours (default 10) and
        "patch_neighbour_buffer_de_accurate" for charts made with a
        pre-conditioning profile (default 5).

        Until beta 15 the one buffer applied to BOTH kinds of chart. So a user
        who had moved it away from its default 10 gets that number in the new
        buffer too: otherwise their checking of pre-conditioning-profile charts
        would silently become stricter (their own number replaced by 5). A
        stored 10 is only an echo of the default (Save in Preferences writes
        every key), and the designed pair 10/5 applies. A value already in the
        new key is never overwritten."""
        raw = self._qs.value("patch_neighbour_buffer_de", None)
        if raw is None:
            return False
        if self._qs.value("patch_neighbour_buffer_de_accurate", None) is not None:
            return False
        try:
            val = float(raw)
        except (TypeError, ValueError):
            return False
        if abs(val - 10.0) <= 1e-9:
            return False
        self._qs.setValue("patch_neighbour_buffer_de_accurate", val)
        return True

    def _migrate_patch_warn_two_limits(self) -> bool:
        """schema 25 (#182, Sebastian 5956560815 approving proposal A, Knut
        5956552085): the single patch-read limit "patch_read_warn_de" became
        two, one per kind of chart (estimated expected colours: default 95;
        ACCURATE_EXPECTED_VALUES: default 30, ArgyllCMS's own thresholds).

        A user who had moved the old limit away from its default 50 keeps that
        number as the ESTIMATED-chart limit, because every chart they measured
        with it was one (no profile-made chart carried its keyword far enough
        to be told apart before). Otherwise both new defaults apply. The old
        key is removed either way.

        This replaces the schema-8 floor migration, which reset any value
        above 50: with 95 as the new default, a raised value is no longer
        "hiding misreads", it is the user's choice. A stored echo of the
        older default 20 has already been dropped by _SUPERSEDED_DEFAULTS
        before this runs, so it falls through to the new defaults too."""
        raw = self._qs.value("patch_read_warn_de", None)
        if raw is None:
            return False
        self._qs.remove("patch_read_warn_de")
        try:
            val = float(raw)
        except (TypeError, ValueError):
            return True
        if abs(val - 50.0) > 1e-9 \
                and self._qs.value("patch_read_warn_de_estimated", None) is None:
            self._qs.setValue("patch_read_warn_de_estimated", val)
        return True

    def _migrate_margin_landscape_jig(self) -> bool:
        """schema 7 (#125): give i1Pro / i1Pro 3+ A4 & Letter *Landscape* the jig
        margins, matching portrait. Upgrades a stored ``margin_thresholds`` blob
        in place, but only for combos that still hold the old plain-9 default —
        a value the user customised in Settings is left untouched. Returns True
        when the blob was changed. Fresh installs need nothing (the seed already
        carries the new values)."""
        raw = self._qs.value("margin_thresholds", None)
        if not raw:
            return False
        try:
            table = parse_margin_thresholds(str(raw))
        except Exception:  # noqa: BLE001
            return False
        table, changed = upgrade_margin_landscape_jig(table)
        if changed:
            self._qs.setValue("margin_thresholds",
                              serialize_margin_thresholds(table))
        return changed

    def _migrate_colormunki_margins(self) -> bool:
        """schema 13 (#131, Knut): the ColorMunki needs 30 mm at the top and
        10 mm at the bottom on every page size. Upgrades a stored
        ``margin_thresholds`` blob in place, but only for rows still holding the
        old 6/6/24/6 default — a value the user set is left untouched. Fresh
        installs need nothing (the seed already carries the new values)."""
        raw = self._qs.value("margin_thresholds", None)
        if not raw:
            return False
        try:
            table = parse_margin_thresholds(str(raw))
        except Exception:  # noqa: BLE001
            return False
        table, changed = upgrade_colormunki_margins(table)
        if changed:
            self._qs.setValue("margin_thresholds",
                              serialize_margin_thresholds(table))
        return changed

    def _migrate_i1pro_room_for_the_letters(self) -> bool:
        """schema 40 (4.3.131): the i1Pro and i1Pro 3+ rows get room for the
        strip letters (:func:`upgrade_i1pro_room_for_the_letters`) in a STORED
        table. Nothing stored: nothing to do, the seed carries them. True when
        it wrote."""
        raw = self._qs.value("margin_thresholds", None)
        if not raw:
            return False
        try:
            import json
            doc = json.loads(str(raw))
        except (ValueError, TypeError):
            return False           # corrupt: parse falls back to the seeds
        if not isinstance(doc, dict):
            return False
        table, changed = upgrade_i1pro_room_for_the_letters(doc)
        if changed:
            self._qs.setValue("margin_thresholds",
                              serialize_margin_thresholds(table))
        return changed

    def _migrate_cr30_spectroscan_rows(self) -> bool:
        """schema 37 (4.3.95): the CR30 and SpectroScan Instrument Limits rows
        (:func:`add_cr30_spectroscan_rows`), added to a STORED table only
        where it holds no row for that instrument and paper. Nothing stored:
        nothing to do, the seed carries them. True when it wrote."""
        raw = self._qs.value("margin_thresholds", None)
        if not raw:
            return False
        try:
            import json
            doc = json.loads(str(raw))
        except (ValueError, TypeError):
            return False           # corrupt: parse falls back to the seeds
        if not isinstance(doc, dict):
            return False
        table, changed = add_cr30_spectroscan_rows(doc)
        if changed:
            self._qs.setValue("margin_thresholds",
                              serialize_margin_thresholds(table))
        return changed

    def _migrate_colormunki_top_margin_33(self) -> bool:
        """schema 19 (#151, Knut 2026-08-14): the ColorMunki's top margin goes
        from 30 mm to 33 mm on every page size — the two knobs on its underside
        catch on the edge of the sheet when a strip is started.

        Upgrades a stored ``margin_thresholds`` blob in place, but only rows
        still holding a shipped default. A threshold the user tuned is left
        untouched. Fresh installs need nothing — the seed carries 33 already.
        """
        raw = self._qs.value("margin_thresholds", None)
        if not raw:
            return False
        try:
            table = parse_margin_thresholds(str(raw))
        except Exception:  # noqa: BLE001
            return False
        table, changed = upgrade_colormunki_top_margin_33(table)
        if changed:
            self._qs.setValue("margin_thresholds",
                              serialize_margin_thresholds(table))
        return changed

    def _migrate_i1pro3_ruler_description(self) -> bool:
        """schema 24 (Knut 2026-09-17): the i1Pro 3+ rows name the XL ruler.

        Upgrades a stored `margin_thresholds` blob in place, and only rows
        still holding the shipped default. Fresh installs need nothing, the
        seed carries the new name already.
        """
        raw = self._qs.value("margin_thresholds", None)
        if not raw:
            return False
        try:
            table = parse_margin_thresholds(str(raw))
        except Exception:  # noqa: BLE001
            return False
        table, changed = upgrade_i1pro3_ruler_description(table)
        if changed:
            self._qs.setValue("margin_thresholds",
                              serialize_margin_thresholds(table))
        return changed

    def _migrate_sound_defaults(self) -> list:
        """schema 20 (#148, Knut 2026-08-14): three sounds get better defaults.

        After living with the pack through a real measurement he asked for
        *"Patch reading looks off"* to be **bump**, *"Measurement finished"* to
        be **chime-long** and *"Profile build finished"* to be **applause**.

        Preferences → Save writes every key, so anyone who has ever opened that
        dialog carries a stored copy of the old choice that is only an echo of
        the old default. Those echoes are dropped so they resolve to the new
        value. A sound the user actually chose is left exactly as it is.
        """
        dropped = []
        try:
            from core.sound import SUPERSEDED_DEFAULT_CHOICE
        except Exception:      # noqa: BLE001 — never block start-up
            return dropped
        for event, old in SUPERSEDED_DEFAULT_CHOICE.items():
            key = f"sound_choice_{event}"
            raw = self._qs.value(key, None)
            if raw is not None and str(raw) == old:
                self._qs.remove(key)
                dropped.append(f"{key} ({old} → default)")
        return dropped

    def _migrate_helper_marker_sizes(self) -> list:
        """schema 21 (#152, Knut 2026-08-14): both marker distances become 2.0 mm.

        After seeing them on a real sheet he asked for it plainly: *"change the
        default value for the two spinboxes to 2.0 mm (same for both)"* — in
        place of 1.0 mm from the edge and a 3.0 mm dash.

        Preferences → Save writes every key, so anyone who has ever opened that
        dialog carries a stored copy of the old default that is only an echo of
        it. Those echoes are dropped so they resolve to the new value. A
        distance the user actually set themselves is left exactly as it is —
        which is why each key is checked against its own old default rather than
        cleared outright.
        """
        dropped = []
        for key, old in (("helper_marker_edge_mm", 1.0),
                         ("helper_marker_len_mm", 3.0)):
            raw = self._qs.value(key, None)
            if raw is None:
                continue
            try:
                if abs(float(raw) - old) > 1e-9:
                    continue           # the user's own choice — leave it
            except (TypeError, ValueError):
                continue
            self._qs.remove(key)
            dropped.append(f"{key} ({old} → 2.0)")
        return dropped

    def _migrate_colormunki_min_samples(self) -> bool:
        """schema 14 (#131, Knut 2026-07-27): the ColorMunki's minimum readings
        per patch drops from 30 to 23.

        Knut's practical tests read a strip well at 5-6 seconds where the vendor
        figures imply 7.5, and the profiles came out good — so 30 was holding
        users to a pace the instrument does not actually need. Preferences → Save
        writes every key, so anyone who has ever opened that dialog carries a
        stored 30 that is only an echo of the old default; that echo is dropped
        so it resolves to the new value. A number the user chose themselves is
        left exactly as it is.
        """
        key = "pace_min_samples_colormunki"
        raw = self._qs.value(key, None)
        if raw is None:
            return False
        try:
            if int(float(raw)) != 30:      # the user's own choice — leave it
                return False
        except (TypeError, ValueError):
            return False
        self._qs.remove(key)
        return True

    def _migrate_margin_i1pro_tall_bottom(self) -> bool:
        """schema 12 (#130): raise the i1Pro A4 Portrait / A3 Landscape bottom
        margin to 19 mm so the seeded chart stays under the 240 mm strip-length
        limit. Upgrades a stored ``margin_thresholds`` blob in place, but only for
        combos that still hold the old 9 mm jig default — a customised value is
        left untouched. Fresh installs need nothing (the seed already carries 19)."""
        raw = self._qs.value("margin_thresholds", None)
        if not raw:
            return False
        try:
            table = parse_margin_thresholds(str(raw))
        except Exception:  # noqa: BLE001
            return False
        table, changed = upgrade_margin_i1pro_tall_bottom(table)
        if changed:
            self._qs.setValue("margin_thresholds",
                              serialize_margin_thresholds(table))
        return changed

    def get(self, key: str, default: Any = None) -> Any:
        # Until 4.3.8 "use_native_print_dialog" was forced True on Windows,
        # where ChromIQ had no route of its own. Since #205 it has one, and a
        # stored value counts as on macOS. A False stored before 4.3.8 cannot
        # exist: the Windows Preferences had no box to untick, and the forced
        # value is what they saved (_save_and_close writes every key).
        fallback = DEFAULTS.get(key, default)
        val = self._qs.value(key, fallback)
        # QSettings can return strings for booleans — coerce
        if isinstance(fallback, bool) and isinstance(val, str):
            val = val.lower() in ("true", "1", "yes")
        elif isinstance(fallback, int) and isinstance(val, str):
            try:
                val = int(val)
            except ValueError:
                val = fallback
        elif isinstance(fallback, float) and isinstance(val, str):
            try:
                val = float(val)
            except ValueError:
                val = fallback
        if key == "compliance_default_set":
            # K36-1 (B8-1072): a pair written before the rule, or by a path
            # that did not ask it, is repaired to the standard's set here.
            held = self._default_set_held(str(val or ""))
            if held != str(val or ""):
                log.warning("the default limit set %r cannot stand beside the "
                            "default report type %r (K36-1); it is now %r",
                            val, self.get("report_default_type", ""), held)
                self._qs.setValue(key, held)
                val = held
        return val

    def _default_set_held(self, set_id: str,
                          type_id: "str | None" = None) -> str:
        """*set_id* held to the default report type (K36-1, Knut #182
        5820871320): an ISO type is judged against an ISO set, so beside one
        any other set becomes the type's own standard's set."""
        try:
            from workflow.measurement_report import set_held_to_type
            if type_id is None:
                type_id = str(self.get("report_default_type", "") or "")
            return set_held_to_type(str(type_id or ""), set_id)
        except Exception:      # noqa: BLE001 — never break a read over this
            log.debug("could not hold the default set to the type",
                      exc_info=True)
            return set_id

    def set(self, key: str, value: Any) -> None:
        if key in UNLOGGED_VALUE_KEYS:
            # 4.3.50: the value names a device (a serial, an id, an address)
            # or is a salt: the app log, the file a tester sends, says only
            # that the key was written
            log.debug("settings.set %s = <%d characters, not logged>", key,
                      len(str(value)) if value is not None else 0)
        else:
            log.debug("settings.set %s = %r", key, value)
        if key in _LOGGED_OPTION_KEYS:
            # A1 (4.3.50): a Beta switch or an option a reading depends on is
            # named in the app log when it CHANGES (Preferences writes every
            # key on OK, changed or not). Never raises into the caller.
            try:
                was = self.get(key)
                if _beta_show(was) != _beta_show(value):
                    log.info("option changed: %s=%s (was %s)", key,
                             _beta_show(value), _beta_show(was))
            except Exception:      # noqa: BLE001
                pass
        # **NO WRITE LEAVES AN ISO DEFAULT TYPE BESIDE A NON-ISO DEFAULT SET
        # (K36-1, challenge 4 of beta 42, B8-1072).** Guarded here, at the
        # one door every writer goes through, and not only in the windows
        # that offer the choice: a window that forgot to ask wrote the pair.
        if key == "compliance_default_set":
            held = self._default_set_held(str(value or ""))
            if held != str(value or ""):
                log.warning("refused %r as the default limit set beside the "
                            "default report type %r (K36-1); wrote %r",
                            value, self.get("report_default_type", ""), held)
                value = held
        if key == "use_native_print_dialog":
            # counted only when the value really changes: Preferences writes
            # every key on OK, changed or not
            was = bool(self.get(key, False))
            self._qs.setValue(key, value)
            if bool(value) != was:
                self._qs.setValue(
                    "print_dialog_setting_changes",
                    int(self.get("print_dialog_setting_changes", 0) or 0) + 1)
                log.info("Use default macOS printer dialog switched %s: each "
                         "project asks again how a PostScript printer gets "
                         "the chart", "on" if value else "off")
            return
        self._qs.setValue(key, value)
        if key == "report_default_type":
            _raw = str(self._qs.value("compliance_default_set",
                                      DEFAULTS["compliance_default_set"])
                       or "")
            held = self._default_set_held(_raw, str(value or ""))
            if held != _raw:
                log.warning("the default report type %r moved the default "
                            "limit set from %r to %r (K36-1)",
                            value, _raw, held)
                self._qs.setValue("compliance_default_set", held)

    def is_stored(self, key: str) -> bool:
        """Has this key ever been WRITTEN, as opposed to answered by a default?

        :meth:`get` cannot tell you: it falls back to ``DEFAULTS``, so a key
        nobody has ever touched and a key deliberately set to today's default
        read exactly the same. The difference matters, because a stored key
        stops following a changed default and needs a migration to move it —
        so code that puts a value back after undoing something must be able to
        put "it was never there" back too.
        """
        try:
            return bool(self._qs.contains(key))
        except Exception:      # noqa: BLE001 — never break a caller over this
            log.debug("could not ask whether %s is stored", key, exc_info=True)
            return True        # the safe answer: treat it as written

    def unset(self, key: str) -> None:
        """Remove a key so it answers with the DEFAULT again.

        The counterpart to :meth:`is_stored`. Not a reset: it removes one key,
        and :meth:`get` then falls back to ``DEFAULTS`` exactly as it did before
        anything wrote it.
        """
        log.debug("settings.unset %s", key)
        try:
            self._qs.remove(key)
        except Exception:      # noqa: BLE001
            log.warning("could not remove the setting %s", key, exc_info=True)

    def sync(self) -> None:
        """Write everything to disk NOW.

        ChromIQ leaves via ``os._exit`` — QtWebEngine and SIP crash if the
        interpreter is allowed to finalize (issue #38) — and ``os._exit`` skips
        every bit of cleanup, including the flush QSettings normally performs
        when it is destroyed or when its timer next fires. So anything written
        during ``closeEvent`` could simply never reach disk, and whichever value
        happened to be flushed once stayed for good.

        That is what made ChromIQ always reopen on the Measure tab whatever tab
        you actually left it on (Knut, #130 2026-07-29). Called at the end of
        ``closeEvent``, while the event loop is still alive, which is the only
        safe moment.
        """
        try:
            self._qs.sync()
        except Exception:      # noqa: BLE001 — never block the app closing
            log.warning("could not flush settings to disk", exc_info=True)

    def reset_to_defaults(self) -> None:
        presets = self._qs.value("manual_presets", "")
        self._qs.clear()
        if presets:
            self._qs.setValue("manual_presets", presets)
        log.info("Settings reset to factory defaults")

    def save_tab_defaults(self, prefix: str, values: dict[str, Any]) -> None:
        """Save a dict of key→value under a given prefix."""
        for k, v in values.items():
            self.set(f"{prefix}_{k}", v)

    # ------------------------------------------------------------------
    # Margin thresholds (JSON blob; see default_margin_thresholds)
    # ------------------------------------------------------------------
    def get_margin_thresholds(self) -> dict[str, dict[str, Any]]:
        """The per-combo margin-threshold table, falling back to the seeds.

        Stored as a JSON string under ``margin_thresholds`` so the whole
        editable matrix round-trips through QSettings as one value.
        """
        return parse_margin_thresholds(self.get("margin_thresholds", ""))

    def set_margin_thresholds(self, table: dict[str, dict[str, Any]]) -> None:
        self.set("margin_thresholds", serialize_margin_thresholds(table))

    # ------------------------------------------------------------------
    # Measurement Report limit-set overrides (#182; JSON blob)
    # ------------------------------------------------------------------
    def get_compliance_overrides(self) -> dict[str, dict[str, Any]]:
        """``{set_id: {row_id: number | None}}``: only the cells the user
        changed in the Report limits window, for the editable sets."""
        return parse_compliance_overrides(str(self.get("compliance_set_overrides", "") or ""))

    def set_compliance_overrides(self, table: dict[str, dict[str, Any]]) -> None:
        self.set("compliance_set_overrides", serialize_compliance_overrides(table))

    # ------------------------------------------------------------------
    # Strip-indicator styling defaults (Knut #93)
    # ------------------------------------------------------------------
    def indicator_style(self) -> dict[str, Any]:
        """The app-wide strip-indicator styling as ``{recipe_field: value}``
        (typed to each DEFAULTS entry)."""
        return {field: self.get(key) for field, key in INDICATOR_STYLE_KEYS.items()}

    def apply_indicator_style(self, recipe):
        """Return *recipe* with its label-style fields overlaid from Preferences
        — but ONLY when the recipe expresses no opinion of its own.

        A CHART'S OWN LABEL STYLE WINS. Knut, 4.1.5-beta.6: *"the Preferences
        'Strip indicator style' should only be regarded as a default, but every
        saved chart should have the same label settings in the Create Chart
        Manual tab (expert options) in order for a chart to be rendered
        correctly."* His Scanner-A4 preset came back with 12 pt row numbers
        because a size he had once set for a different instrument was overlaid
        onto it here, on every build.

        So the overlay now runs only while ``recipe.label_style_explicit`` is
        False, which is the state of every recipe written before that field
        existed — those keep following Preferences and render exactly as they
        do today. See :class:`LayoutRecipe` for why the question is a separate
        flag and not "is the size still 0?".
        """
        from dataclasses import replace
        if getattr(recipe, "label_style_explicit", False):
            return recipe
        style = self.indicator_style()
        # AN i1iO RECIPE IN THE LANDSCAPE SHEET'S WORDS (the i1iO redesign,
        # decision B2): 4.3.83 read these shared values in the upright page's
        # words on an i1iO chart, so they are turned as its stored recipe is
        # (`page_frame.landscape_label_style`) and the chart stays the same.
        if (getattr(recipe, "instrument", "") == "IO2"
                and getattr(recipe, "i1io_field_frame", 0)):
            from workflow.layout_engine.page_frame import landscape_label_style
            style = landscape_label_style(style)
        return replace(recipe, **style)
