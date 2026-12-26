"""Help texts of ArgyllCMS options that are shown in more than one place.

Guided and Manual, and some of the tool windows, offer the same option. Its
help is written once, here, so that two places cannot come to say different
things. Each function returns the text in the language of the interface;
the English stands in the constants, which `scripts/i18n_extract.py` finds
through the `tr()` calls below them.
"""
from __future__ import annotations

from core.i18n import tr


PROFILE_QUALITY = (
    "How finely the profile describes your printer. A profile holds a table "
    "of colours, and the quality decides how many points that table has "
    "along each side.\n\n"
    "**If unsure:** choose Medium. ArgyllCMS strongly advises starting there "
    "and trying other settings only after you have seen the result. A wrong "
    "choice does no lasting harm: you can build the profile again from the "
    "same measurement.\n\n"
    "For an RGB printer the main table has this many points per side:\n"
    "• **Low:** 9, for a quick test\n"
    "• **Medium:** 17, a good balance\n"
    "• **High:** 33, finer, and slower to build\n"
    "• **Ultra:** 45, very slow and a large file. ArgyllCMS calls it a test "
    "setting and advises against using it.\n\n"
    "For CMYK printers the tables that lead from the inks to the colours "
    "have fewer points, because every ink adds a whole direction to them. "
    "The tables used for printing are as fine as with RGB.\n\n"
    "A finer table does not add knowledge about your printer. That comes "
    "from the chart: more patches and careful readings usually help more "
    "than a higher setting here.")


B2A_QUALITY = (
    "A profile works in two directions: from printer values to colours, and "
    "back from colours to printer values. **For every print, your print "
    "program uses the way back,** with every rendering intent, and this "
    "setting concerns only the tables for that. (B2A is their technical "
    "name.)\n\n"
    "**If unsure:** leave it unticked. These tables then follow the main "
    "quality setting.\n\n"
    "**A lower quality, or “None”,** builds faster and makes a smaller file, "
    "but your prints become less exact, so do not use it for a profile you "
    "print with. It is only of use for a profile that you do not print with, "
    "for example one you want only as a guide for making the next chart.")


MEASUREMENT_NOISE = (
    "How uneven your readings are, as a percentage. Even the same "
    "patch never measures exactly the same twice. ArgyllCMS uses this "
    "number to decide how closely the profile follows each single "
    "patch, and how much it evens them out.\n\n"
    "**If unsure:** leave it at 0.5, the standard value for a good "
    "inkjet printer and a good instrument.\n\n"
    "**Higher:** for a device that varies more, such as a laser "
    "printer, or for a less exact instrument. ArgyllCMS suggests two "
    "to four times the standard value, that is 1 to 2. The profile "
    "becomes smoother, and single bad readings do less harm. If you go "
    "too high, real details are smoothed away as well.\n\n"
    "**Lower:** the profile follows each patch more closely, also its "
    "errors. That only makes sense with very steady readings, for "
    "example averaged ones.\n\n"
    "It does not repair a badly read patch. Measuring that patch again "
    "is always better.")


DARK_EMPHASIS = (
    "**This option has no effect at present.** ArgyllCMS uses it only for "
    "screens and projectors. When it builds a profile for a printer, a "
    "scanner or a camera, it ignores the value, and so does the ChromIQ "
    "profile engine.\n\n"
    "**Leave it at 1.0.** Another value does no harm, but it changes nothing "
    "either.\n\n"
    "**If your shadows need more care,** use a chart with more patches, or a "
    "higher Profile Quality.")


ILLUMINANT_BUILD = (
    "The light under which the colours of your print are worked out. "
    "The instrument measures how the print reflects light; how that "
    "looks depends on the lamp or daylight falling on it.\n\n"
    "**If unsure:** leave it at D50. Profiles are made for D50, and "
    "programs expect it.\n\n"
    "The other choices are daylight (D65), an older daylight (C), "
    "household bulbs (A) and fluorescent tubes (F5, F8, F10). D50M2 is "
    "D50 without its ultraviolet part. They are for special work, for "
    "example a print that will only ever hang under one known lamp. In "
    "ordinary use such a profile gives colours that look wrong.\n\n"
    "When you check the profile later, choose the same light there.\n\n"
    "It only works if your measurement holds spectral data, that is, a "
    "full reading of the light and not just colour values.")


OBSERVER_BUILD = (
    "The “observer” describes how an average person sees colours. "
    "There are several, made from different tests and for different "
    "sizes of coloured areas.\n\n"
    "**If unsure:** leave it at 1931 2°. Profiles are made for it, and "
    "programs expect it.\n\n"
    "The 1964 10° observer describes larger areas of colour, such as a "
    "poster seen from close by. The 2015 ones come from newer "
    "research. Such a profile no longer fits the usual colour "
    "management, so use them only for experiments.\n\n"
    "When you check the profile later, choose the same observer "
    "there.\n\n"
    "It only works if your measurement holds spectral data, that is, a "
    "full reading of the light and not just colour values.")


PROFILE_ALGORITHM = (
    "How the profile stores colours inside. Both choices are tables of "
    "colours; cLUT means colour look-up table.\n\n"
    "**If unsure:** choose Lab cLUT. ArgyllCMS calls it the most robust and "
    "accurate choice in general.\n\n"
    "**XYZ cLUT** stores the colours as amounts of light. It can suit "
    "devices that mix light, such as screens. For a printer it is less "
    "reliable, above all with few or unevenly spread patches.\n\n"
    "If a profile made with XYZ cLUT looks worse, build it again with Lab "
    "cLUT. The measurement stays the same.")


PROFILE_DESCRIPTION = (
    "The name you will see in Photoshop, Lightroom and the print dialog. "
    "Choose one you will recognise months from now, for example with "
    "printer, paper and date.\n\n"
    "**If unsure:** leave it as it is. ChromIQ suggests a name from your "
    "project and the descriptions you have given:\n\n"
    "    <project name>-<run description>-<calibration description>\n\n"
    "Parts you have left empty are left out, together with their hyphen. The "
    "calibration part appears only for a profile that was built using a "
    "calibration.\n\n"
    "**It is only a suggestion.** As soon as you type your own text here, "
    "ChromIQ never changes it again. Clear the field if you want the "
    "suggestion back.\n\n"
    "It changes no colour, and not the name of the .icc file, which follows "
    "your project.")


PERCEPTUAL_OVERRIDE = (
    "The perceptual intent is meant for photos: colours your printer cannot "
    "print are gently eased inwards, so that the whole picture still looks "
    "natural. This option chooses another recipe for that easing.\n\n"
    "**If unsure:** leave it unticked. ArgyllCMS then uses its own "
    "perceptual recipe, which is made for this.\n\n"
    "**If you want to try it:** the recipes differ in how strongly colours "
    "are pulled in, and in how well lightness and hue are kept. Print the "
    "same picture with both profiles and compare. The recipes named "
    "“Absolute” are not meant for this table, and ArgyllCMS warns that they "
    "will probably not work as expected.\n\n"
    "**If you do not like the result,** untick it and build the profile "
    "again. Only prints made with Perceptual are affected.\n\n"
    "It only has an effect with a gamut source (-s or -S), the profile of "
    "the colour space your images are in. Without one there is no easing to "
    "change.")


SATURATION_OVERRIDE = (
    "The saturation intent is meant for charts, business graphics and "
    "bold artwork, where vivid colour matters more than an exact "
    "match. This option chooses another recipe for it.\n\n"
    "**If unsure:** leave it unticked. For photos and fine art you do "
    "not need the saturation intent at all.\n\n"
    "It only has an effect with “Perceptual + Saturation (-S)” as the "
    "gamut source, because only then does the profile get a saturation "
    "table of its own.")


GAMUT_SOURCE = (
    "“Gamut” means the range of colours. Your images can hold colours that "
    "your printer cannot print. For the Perceptual rendering intent (the way "
    "of printing meant for photos), ArgyllCMS gently squeezes the colours of "
    "an image until they fit. For that it has to know how large the colour "
    "range of your images is.\n\n"
    "**If unsure:** choose “Perceptual + Saturation (-S)” and keep "
    "ClayRGB1998.icm. This suits most photos. If all your images are sRGB, "
    "as phone pictures and pictures from the web mostly are, choose sRGB.icm.\n\n"
    "**If you choose wrongly,** your profile still works. Only prints made "
    "with Perceptual or Saturation look a little duller or less smooth than "
    "they could. Relative and Absolute Colorimetric are not affected.\n\n"
    "**None:** the profile gets no special treatment for Perceptual or "
    "Saturation. Prints made with those intents then look like prints made "
    "with a colorimetric one: colours that do not fit are cut off at the "
    "edge of what the printer can do.\n\n"
    "**Perceptual only (-s):** makes the squeezed table for Perceptual. "
    "Saturation uses the same table.\n\n"
    "**Perceptual + Saturation (-S):** also makes a table of its own for "
    "Saturation, which keeps colours as vivid as possible and is meant for "
    "charts and graphics. Photos printed with Perceptual come out the same "
    "either way.\n\n"
    "**Which source profile to choose:**\n\n"
    "• **ClayRGB1998.icm (the default):** this is AdobeRGB (1998). ArgyllCMS "
    "ships it under another name for trademark reasons. It holds nearly "
    "every colour of sRGB as well.\n\n"
    "• **sRGB.icm:** smaller, so less squeezing is needed.\n\n"
    "• **ProPhoto RGB or another very large space:** ArgyllCMS warns against "
    "these. Ordinary images are then squeezed too much and look dull. If you "
    "edit in ProPhoto, AdobeRGB is usually still the better choice here.\n\n"
    "You find these files in the “ref” folder of ArgyllCMS, or use any other "
    "RGB working space profile you have.")


MEDIA_SURFACE = (
    "Writes into the profile whether the paper is glossy or matte. It "
    "is information only: it changes no colour, and most programs do "
    "not use it.\n\n"
    "**If unsure:** leave it at “Glossy / Reflective”, which is what "
    "ArgyllCMS writes by itself. Choose “Matte” for a matte paper if "
    "you like the note to be right.")


COLOR_TYPE = (
    "Writes into the profile whether the material is for colour or for "
    "black and white. It is information only: it changes no colour, "
    "and it does not turn the profile into a black and white profile.\n\n"
    "**If unsure:** leave it at “Color media”. The black and white "
    "choice is only for a set of inks or a paper that can show no "
    "colours.")


NO_INPUT_CURVES = (
    "Before a colour is looked up in the profile's table, a simple "
    "curve for each channel evens out the way the printer reacts, so "
    "that the points of the table are put to better use. This option "
    "leaves out the part of these curves that follows the printer.\n\n"
    "**If unsure:** leave it off. Without the curves the profile is "
    "normally less exact.\n\n"
    "It is only of use for finding faults, for example to see whether "
    "an unusual result comes from the curves or from the table.")


NO_OUTPUT_CURVES = (
    "After a colour has been looked up in the profile's table, a "
    "second set of simple curves turns the result into the final "
    "values. This option leaves these last curves out.\n\n"
    "**If unsure:** leave it off. Without the curves the profile is "
    "normally less exact.\n\n"
    "It is only of use for finding faults, for example to see whether "
    "an unusual result comes from the curves or from the table.")


NO_GRID_CURVES = (
    "The points of the profile's table are not simply spread evenly. "
    "Curves for each channel place them so that they cover the "
    "printer's colours well. This option leaves out that placing.\n\n"
    "**If unsure:** leave it off. The points are then where they help "
    "most.\n\n"
    "It is only of use for finding faults, for example to see whether "
    "an unusual result comes from where the points lie.")


NO_EMBEDDED_DATA = (
    "ArgyllCMS normally stores a copy of your measurement inside the "
    "profile. This option leaves it out, and the file becomes "
    "smaller.\n\n"
    "**If unsure:** leave it off. The colours are the same either way, "
    "and the copy is useful: the measurement can be taken out of the "
    "profile again later, and other ArgyllCMS tools need it to work "
    "out the real ink limits of a calibrated printer.\n\n"
    "**When to switch it on:** if you pass the profile on and do not "
    "want to give your measurement away, or if the file has to be "
    "small.")


PRESETS = (
    "Save all settings of the Manual module under a name, and bring "
    "them back with one click.\n\n"
    "• **+** saves the current settings as a new preset.\n"
    "• **−** deletes the preset you have chosen.\n"
    "• **▢** opens the folder with this tab's presets in {manager}.\n\n"
    "Choose a preset in the list and all its values are set at once. "
    "The first entry, “none”, goes back to the defaults you have "
    "saved, or to ChromIQ's own values if you have saved none.\n\n"
    "Each preset is a small .json file. To share one, open the folder, "
    "copy the file and send it to a friend. To use a preset you were "
    "given, put the file into the same folder on your computer; "
    "ChromIQ finds it the next time it starts.")


DELTA_E = (
    "ΔE (Delta E) is the size of a colour difference: the larger the "
    "number, the easier it is to see. There are several ways to work "
    "it out.\n\n"
    "• **CIEDE2000:** the newest of the three, and closest to what the "
    "eye sees. **If unsure:** use this one.\n"
    "• **CIE94:** an older one, between the other two.\n"
    "• **CIE76:** the first and simplest. It makes differences in "
    "strong colours look larger than they are to the eye.\n\n"
    "Only compare numbers made with the same formula. The same print "
    "gives different values with each of them, and the threshold for "
    "measuring again below should fit the formula you choose.")


CHECK_INTENT = (
    "Decides whether the colour of the paper counts in the check.\n\n"
    "**If unsure:** leave it at Absolute colorimetric. It is right for "
    "checking a profile against the measurement it was built from, which is "
    "what this tab normally does.\n\n"
    "• **Absolute colorimetric:** compares the colours exactly as they were "
    "measured, paper colour included.\n"
    "• **Relative colorimetric:** treats the paper white as pure white and "
    "compares the other colours with it. ArgyllCMS does not advise this for "
    "checking a profile against its own measurement, because the errors "
    "shown are then not the real ones.\n\n"
    "The choice changes only the numbers of the check, never the profile.")


CHECK_SORT = (
    "Lists the patches with the largest colour errors first, instead of in "
    "the order of the chart.\n\n"
    "**If unsure:** leave it on. It is a quick way to find misread patches: "
    "if a few patches at the top stand out clearly from the rest, measure "
    "those again.\n\n"
    "It works only with “Verbosity” set to per-patch. The results themselves "
    "stay the same.")


CHECK_VERBOSITY = (
    "How much the check tells you.\n\n"
    "**If unsure:** use Per-patch.\n\n"
    "• **Per-patch:** lists the colour error of every single patch. ChromIQ "
    "needs this to show which strips you should measure again.\n"
    "• **Summary only:** shows just the average and the largest error.\n\n"
    "The check itself is the same either way.")


CHECK_THRESHOLD = (
    "Decides when ChromIQ suggests measuring a strip again. A strip is "
    "suggested as soon as one patch on it has a colour error (ΔE) "
    "above this number.\n\n"
    "**If unsure:** leave it at 2.0. That is our suggestion for most "
    "RGB printers.\n\n"
    "**Lower, for example 1.0:** stricter. Strips with small errors "
    "are suggested too, so there is more to measure.\n\n"
    "**Higher, for example 3.0 or 4.0:** only the worst strips are "
    "suggested.\n\n"
    "This does not change the check itself, only which strips appear "
    "in the suggestion.")


CHECK_ILLUMINANT = (
    "The light under which colours are compared. The instrument "
    "measures how the print reflects light; how this looks depends on "
    "the lamp or daylight that falls on it.\n\n"
    "**If unsure:** leave it at D50, the standard for prints and "
    "profiles.\n\n"
    "**Important:** use the same light the profile was built with. If "
    "you choose another one here, the check shows errors that are not "
    "there.\n\n"
    "It only works if your measurement holds spectral data, that is, a "
    "full reading of the light and not just colour values.")


CHECK_OBSERVER = (
    "The “observer” describes how an average person sees colours. "
    "There are several, made from different tests and for different "
    "sizes of coloured areas.\n\n"
    "**If unsure:** leave it at 1931 2°, the standard for prints and "
    "profiles.\n\n"
    "**Important:** use the same observer the profile was built with. "
    "If you choose another one here, the check shows errors that are "
    "not there.\n\n"
    "It only works if your measurement holds spectral data, that is, a "
    "full reading of the light and not just colour values.")


CHECK_PRUNE = (
    "Makes a copy of your measurement without the patches whose colour error "
    "(ΔE) is larger than the number you set. Your original file is not "
    "changed. The copy is saved beside it, and you can load it in Build "
    "Profile to make a new profile.\n\n"
    "**If unsure:** leave it off, and measure the bad patches again instead. "
    "No information is lost that way.\n\n"
    "**When to use it:** when a few patches are clearly much worse than all "
    "the others, and you cannot measure them again.\n\n"
    "**How to choose the number:** look at the list of errors. An example: "
    "if nearly all are below 3 and four patches are above 8, the number 6 "
    "leaves out only those four.\n\n"
    "**If you set it too low,** good patches are lost as well, even the "
    "white or black ones, which a profile needs. Then simply make the copy "
    "again with a higher number.\n\n"
    "**Be careful:** if many patches have large errors, the cause lies "
    "somewhere else, for example in the print or the chart, and leaving "
    "patches out does not cure it. The errors also look better in a new "
    "check just because the worst patches are gone.\n\n"
    "It does not work for printers with more than four inks.")


CHECK_3D = (
    "Makes a 3D picture of the colour errors that you can turn and zoom in "
    "your web browser. Each error is drawn as a line between the measured "
    "colour and the colour the profile gives. Long lines are large errors.\n\n"
    "**If unsure:** leave it off. Switch it on to see where the profile is "
    "weak, for example only in the dark blues. The check itself does not "
    "change.\n\n"
    "It is saved as an extra file beside the profile you check, with the "
    "name of the profile and the ending .x3d.html. Open it with any web "
    "browser. It is not made for printers with more than four inks.")


SKIP_CALIBRATION = (
    "Starts the measurement without first placing the instrument on its "
    "white tile.\n\n"
    "**This is about your instrument, not your printer.** It has nothing to "
    "do with a printer calibration (a .cal file).\n\n"
    "**If unsure:** leave it off. The tile tells the instrument what white "
    "is. The white tile calibration takes only a few seconds, and without a "
    "recent one all your readings can be wrong, so that you have to measure "
    "again.\n\n"
    "**When to switch it on:** only if you have already calibrated the "
    "instrument a short while ago and do not want to repeat it. Some "
    "instruments ask for it anyway when they need it.\n\n"
    "A CR30 chart is read by ChromIQ itself. For it, this option decides "
    "whether ChromIQ shows its own calibration window before the measurement "
    "starts.")


REFINE_RESUME = (
    "Goes on with the measurement you already have for this chart. The "
    "strips you have read are kept, and you read only those that are missing "
    "or that you want to replace.\n\n"
    "**If unsure:** switch it on if you want to keep your old readings.\n\n"
    "**When to use it:** to finish a measurement that was interrupted, or to "
    "read a few strips again after a check has found errors in them.\n\n"
    "**If you leave it off,** you start again from the first strip, and the "
    "new readings take the place of the old ones. ChromIQ warns you before "
    "that happens, unless you have told it not to ask again.\n\n"
    "It appears only when there is already a measurement (.ti3) for this "
    "chart.")


INSTRUMENT_PORT = (
    "The number of the instrument to measure with, for the case that "
    "more than one is connected.\n\n"
    "**If unsure:** leave it at 1. With a single instrument that is "
    "normally right.\n\n"
    "**With several instruments:** ArgyllCMS writes a numbered list of "
    "those it has found into the log when a measurement starts. Type "
    "the number that stands before the one you want to use.")


PROFILE_MAKER = (
    "The name of the maker of your printer, scanner or camera, for example "
    "Epson or Canon. It is stored in the profile as information, and some "
    "programs show it.\n\n"
    "You can leave it empty; ChromIQ then writes its own name there. It does "
    "not change any colour.")


PROFILE_MODEL = (
    "The model of your printer, scanner or camera, for example SC-P900. It "
    "is stored in the profile, and some programs show it.\n\n"
    "You can leave it empty; ChromIQ then uses the profile description. It "
    "does not change any colour.")


PROFILE_COPYRIGHT = (
    "A note about who owns the profile, for example “Copyright 2026 "
    "Anna Example”. It is stored in the profile, and programs that "
    "show profile details can display it.\n\n"
    "It is useful if you pass the profile on to others. You can leave "
    "it empty; ArgyllCMS then writes a general sentence there. It does "
    "not change any colour.")


def profile_quality() -> str:
    return tr(PROFILE_QUALITY)


def b2a_quality() -> str:
    return tr(B2A_QUALITY)


def measurement_noise() -> str:
    return tr(MEASUREMENT_NOISE)


def dark_emphasis() -> str:
    return tr(DARK_EMPHASIS)


def illuminant_build() -> str:
    return tr(ILLUMINANT_BUILD)


def observer_build() -> str:
    return tr(OBSERVER_BUILD)


def profile_algorithm() -> str:
    return tr(PROFILE_ALGORITHM)


def profile_description() -> str:
    return tr(PROFILE_DESCRIPTION)


def perceptual_override() -> str:
    return tr(PERCEPTUAL_OVERRIDE)


def saturation_override() -> str:
    return tr(SATURATION_OVERRIDE)


def gamut_source() -> str:
    return tr(GAMUT_SOURCE)


def media_surface() -> str:
    return tr(MEDIA_SURFACE)


def color_type() -> str:
    return tr(COLOR_TYPE)


def no_input_curves() -> str:
    return tr(NO_INPUT_CURVES)


def no_output_curves() -> str:
    return tr(NO_OUTPUT_CURVES)


def no_grid_curves() -> str:
    return tr(NO_GRID_CURVES)


def no_embedded_data() -> str:
    return tr(NO_EMBEDDED_DATA)


def presets() -> str:
    from core.platform_paths import file_manager_name
    return tr(PRESETS).format(manager=file_manager_name())


def delta_e() -> str:
    return tr(DELTA_E)


def check_intent() -> str:
    return tr(CHECK_INTENT)


def check_sort() -> str:
    return tr(CHECK_SORT)


def check_verbosity() -> str:
    return tr(CHECK_VERBOSITY)


def check_threshold() -> str:
    return tr(CHECK_THRESHOLD)


def check_illuminant() -> str:
    return tr(CHECK_ILLUMINANT)


def check_observer() -> str:
    return tr(CHECK_OBSERVER)


def check_prune() -> str:
    return tr(CHECK_PRUNE)


def check_3d() -> str:
    return tr(CHECK_3D)


def skip_calibration() -> str:
    return tr(SKIP_CALIBRATION)


def refine_resume() -> str:
    return tr(REFINE_RESUME)


def instrument_port() -> str:
    return tr(INSTRUMENT_PORT)


def profile_maker() -> str:
    return tr(PROFILE_MAKER)


def profile_model() -> str:
    return tr(PROFILE_MODEL)


def profile_copyright() -> str:
    return tr(PROFILE_COPYRIGHT)
