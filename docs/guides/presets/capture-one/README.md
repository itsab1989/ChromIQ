# Capture One files for making a camera profile with ChromIQ

Two optional files that set up Capture One the way ChromIQ needs a chart photo
for an ICC camera profile. You can do the same by hand: the ⓘ next to
"Profile format" in ChromIQ's "Build profile with scanner or camera" window
explains every step (Preferences > Beta > "DCP camera profiles" on).

Tested with Capture One Pro 16.9.2 on a Mac, December 2026.

| File | What it is | What it does |
|---|---|---|
| `ChromIQ profiling.costyle` | a Capture One style | sets Base Characteristics > ICC Profile to "No color correction" and Curve to "Linear Response" |
| `ChromIQ profiling TIFF.xml` | a Capture One export recipe | exports a TIFF, 16 bit, uncompressed, with "Embed camera profile", into a sub folder "ChromIQ profiling" next to where your recipe's output goes, named like the photo |

Neither file holds a name, a path or anything else about the computer it was
made on.

## Install

**The style.** In Capture One, open the **Styles and Presets** tool, click its
**…** button and choose **Import Styles and Style Brushes…**, then pick
`ChromIQ profiling.costyle`. Capture One says "Your files have been imported", and
the style is listed under **Custom Styles**.

**The recipe.** Capture One 16.9 has no menu to import an export recipe, so copy
the file by hand:

1. Quit Capture One.
2. In the Finder, choose Go > Go to Folder… and enter
   `~/Library/Application Support/Capture One/Recipes165`
   (the folder of Capture One 16.9; other versions may name it differently).
3. Copy `ChromIQ profiling TIFF.xml` into that folder.
4. Start Capture One: the recipe is listed in the **Export Recipes** tool.

Only the Mac was tested. On Windows the style imports the same way; the recipe
folder there was not checked.

## Use

1. Select the photo of the chart (for a chart with several pages: the photos of
   all pages) and choose the style **ChromIQ profiling** under Custom Styles. Choose
   it once: choosing a style that is already applied takes it off again.
2. Check Base Characteristics: ICC Profile reads "No color correction" and Curve
   reads "Linear Response".
3. Tick the recipe **ChromIQ profiling TIFF** (only that one) and press **Export**.
4. In ChromIQ, pick the TIFF of each page as the scan, choose "ICC profile" as the
   Profile format and build. Then press **Install profile**, quit Capture One and
   start it again: the profile is under Base Characteristics > ICC Profile >
   Show All > Other, listed by its file name. Keep the Curve at "Linear Response"
   while you use it.

Good to know:

- The style stores the curve under the name of the camera it was made with
  (a Canon EOS 5D). Capture One matches it by name: on a Nikon D750 photo it set
  "Linear Response" as well.
- If you save such a style yourself, Capture One warns that saving the ICC
  profile and the curve in a style is not recommended. For this one purpose it is
  what you want.
- White balance is not part of the style: every photo keeps its own.

## Uninstall

- **The style:** quit Capture One and delete `ChromIQ profiling.costyle` from
  `~/Library/Application Support/Capture One/Styles`.
- **The recipe:** quit Capture One and delete `ChromIQ profiling TIFF.xml` from the
  Recipes folder above.
