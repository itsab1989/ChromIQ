# A camera profile for Capture One

**Valid from ChromIQ 4.3.106.** Checked with Capture One Pro 16.9.2 on a Mac,
December 2026.

Capture One uses ICC profiles for cameras, but it does not apply them to the
raw numbers of the camera: it applies them **after its own white balance and
part of its own tone curve**. So the ICC profile ChromIQ builds from the raw
file itself does **not** fit Capture One. A profile for Capture One is built
from a TIFF that **Capture One exported**, with its colour correction switched
off. This guide shows how.

**About the pictures.** The pictures show Capture One's English
interface, and the names in the steps are written exactly as it shows them.
The photos are simulated photos of a ChromIQ chart, and the test profile and
test recipe in them are called "ChromIQ C1 test DELETE".

What you need:

- a ChromIQ chart that you printed and **measured with your instrument**
  (the measurement is the reference for the profile);
- a raw photo of that chart, taken as the
  [camera guide](camera-profiles.md) describes (even light, chart in the
  middle, whites bright but not clipped).

You can do the Capture One settings by hand (part A) or with the ready-made
style and export recipe (part D).

---

## A. In Capture One: the settings for the chart photo

### Step 1: switch off Capture One's colour correction

Open the photo of the chart in Capture One (a new session is a good place
for it). In the **Color** tool tab, find **Base Characteristics**.

Open the **ICC Profile** list. It first shows only the profiles for your
camera, so choose **Show All** near the bottom:

![The ICC Profile list, with Show All at the bottom](images/capture-one/c1-03a-icc-profile-list-show-all.png)

Open the list again: it now lists every profile, and Show All has become
**Show Recommended**:

![The full ICC Profile list, with Effects, Other and Show Recommended](images/capture-one/c1-03c-icc-profile-list-all.png)

Open **Effects** and choose **No color correction**. Capture One writes it
like this, in lower case, in every language:

![Effects > No color correction](images/capture-one/c1-03b-effects-no-color-correction.png)

### Step 2: set the curve to Linear Response

Open the **Curve** list just below and choose **Linear Response**:

![Curve > Linear Response](images/capture-one/c1-04-curve-linear-response.png)

Base Characteristics now reads ICC Profile "Phase One Effects No color
correction" and Curve "Linear Response":

![Base Characteristics after steps 1 and 2](images/capture-one/c1-01-base-characteristics-set.png)

The photo looks flat and a little odd now. That is expected: it is the
picture without Capture One's own colour profile.

![The chart photo with the two settings](images/capture-one/c1-02-window-with-chart.png)

About the white balance: Capture One applies it **before** the ICC profile,
so the profile is made from white balanced colours, and it fits photos that
are white balanced to neutral in the same way. A custom white balance on the
camera, or Capture One's white balance picker on a white patch of the
chart's frame, gives the chart a neutral white. The style in part D does not
change the white balance: every photo keeps its own.

### Step 3: a chart with several pages

If your chart has several pages, you have one photo per page. Set steps 1
and 2 on the photo of one page, then:

1. choose **Adjustments > Copy Adjustments** (⇧⌘C);
2. select the photos of the other pages;
3. choose **Adjustments > Apply Adjustments** (⇧⌘V).

![The Adjustments menu](images/capture-one/c1-09-copy-apply-adjustments.png)

Each photo keeps its own white balance as shot.

### Step 4: export a 16-bit TIFF

In the **Export Recipes** tool, make a recipe (or change one) with these
settings under **Export Format & Size**:

- **Format**: TIFF, **16 bit**;
- **Options**: **Uncompressed**;
- **ICC Profile**: **Embed camera profile**.

![The export format: TIFF, 16 bit, uncompressed, Embed camera profile](images/capture-one/c1-05-export-format-tiff-16bit.png)

Like No color correction, **Embed camera profile** is listed only after
**Show All** in the recipe's ICC Profile list (the short list offers only
Adobe RGB and sRGB):

![The recipe's short ICC Profile list, with Show All](images/capture-one/c1-06a-recipe-icc-short-list.png)

![The recipe's ICC Profile list after Show All](images/capture-one/c1-06-recipe-embed-camera-profile.png)

Select the photo of the chart (or the photos of all pages), tick only this
recipe and press **Export**:

![The recipe ticked, and the Export button](images/capture-one/c1-10a-recipe-export-button.png)

![Two pages selected for one export](images/capture-one/c1-10b-two-pages-selected.png)

---

## B. In ChromIQ: build the profile from the TIFF

1. Open your project on the run you measured, and open **Tools ▸ Build
   profile with scanner or camera (from a scan or photo)**.
2. Choose **"A profile for my scanner or camera, for everyday scanning"** (with
   the camera profiles option on, from 4.3.112: **"A profile for my camera, for
   everyday photos"**) and **"A chart I made in ChromIQ"**. The **Measured chart (.ti3)** field is
   filled in from the run.
3. With the folder button of **"Scan or photo of the target"**, pick the TIFF
   that Capture One exported, **not the raw file**. For a chart with several
   pages, a Page list appears: pick the TIFF of each page for its page.
4. Press **AUTO ALIGN**, then **CHECK ALIGNMENT** (see the
   [camera guide](camera-profiles.md#d-build-the-icc-profile-and-read-the-light-check)).
5. If your ChromIQ shows the **Profile format** row, choose **"ICC profile"**.
   (The row is there while "Camera profiles (beta)" is switched on in
   Preferences > Beta. If your ChromIQ has no such
   switch, DCP profiles are already part of it and the row is always there.
   Without the row, ChromIQ builds an ICC profile anyway.) A DCP cannot be
   made from this TIFF: it is white balanced, and a DCP needs a picture that
   is not.
6. Press **BUILD PROFILE WITH SCANNER OR CAMERA**.

The light check in the log knows Capture One's export: the TIFF carries
Capture One's own profile, whose tone curve is not the sRGB curve, so ChromIQ
first turns its values into the values an sRGB photo would have for the same
light, and judges those. The log says so in a line that starts "This photo
carries its own colour profile". (The picture is of a simulated Capture One
TIFF; a real export names Capture One's profile in that line.)

![The light check of a simulated Capture One TIFF](images/capture-one/en-light-check-c1-tiff.png)

If it says the photo may be too bright, look at the numbers it gives before
you change anything. If the brightest white patches are close to 255, lower
the exposure in Capture One a little (for example by a third of a stop),
export again and build again. If they are clearly below 255, the profile is
not harmed: the warning is a cautious one, and we have checked it only with
simulated exports so far.

---

## C. Install the profile and use it in Capture One

1. After the build, press **INSTALL PROFILE** in ChromIQ. On a Mac it copies
   the profile into your ColorSync profiles folder
   (~/Library/ColorSync/Profiles), on Windows into the Windows colour
   folder. (The button reads "Install ICC profile" only when a DCP was built
   as well.)

   ![The INSTALL PROFILE button after an ICC build](images/capture-one/en-install-profile-button.png)

2. **Quit Capture One and start it again.** Capture One lists a newly
   installed profile only after a restart.
3. In **Base Characteristics > ICC Profile > Show All > Other**, choose
   your profile. It is listed under its **file name** (the name of the .icc
   file), not under your camera:

   ![The ChromIQ profile under Other](images/capture-one/c1-07-other-chromiq-profile.png)

4. **Keep the Curve at Linear Response** while you use the profile. Capture
   One applies its curve before the profile, so another curve gives the
   profile other values than the ones it was measured on. If you want more
   contrast, add it afterwards with the Levels or Curve tool.

![The chart with the ChromIQ profile and Linear Response](images/capture-one/c1-08-chart-with-chromiq-profile.png)

This profile fits **Capture One only**, and only photos from this camera
under similar light.

(Capture One's ICC Profile list also has an **Import** entry at its bottom.
We have not tested it yet; the way above is the tested one.)

---

## D. The ready-made style and export recipe

Two small files do steps 1, 2 and 4 for you. They are in
[presets/capture-one](presets/capture-one/) on this page: download
`ChromIQ profiling.costyle` (the style) and `ChromIQ profiling TIFF.xml` (the
export recipe). Neither file holds a name, a path or anything else about the
computer it was made on.

### Install the style

1. In the **Styles and Presets** tool (in the **Style** tool tab), click
   its **…** button and choose **Import Styles and Style Brushes…**.

   ![The … menu of Styles and Presets](images/capture-one/c1-11-import-styles-menu.png)

2. Pick `ChromIQ profiling.costyle`. Capture One says "Your files have been
   imported":

   ![Your files have been imported](images/capture-one/c1-12-style-imported.png)

3. The style is now listed under **Custom Styles** as **ChromIQ
   profiling** (also in the menu **Adjustments > Styles > Custom Styles**).

### Install the export recipe

Capture One 16.9 has no menu to import an export recipe, so copy the file by
hand:

1. Quit Capture One.
2. In the Finder, choose **Go > Go to Folder…** and enter
   `~/Library/Application Support/Capture One/Recipes165`
   (the folder of Capture One 16.9; other versions may name it differently).
3. Copy `ChromIQ profiling TIFF.xml` into that folder.
4. Start Capture One: the recipe **ChromIQ profiling TIFF** is listed in the
   **Export Recipes** tool.

Only the Mac was tested. On Windows the style imports the same way; the
recipe folder there was not checked.

### Use them

1. Select the photo of the chart (for several pages: the photos of all pages)
   and choose the style **ChromIQ profiling** under Custom Styles. Choose it
   **once**: choosing a style that is already applied takes it off again.
   An applied style is listed at the top of the Styles and Presets tool:

   ![ChromIQ profiling applied, at the top of Styles and Presets](images/capture-one/c1-13-style-in-custom-styles.png)

2. Check Base Characteristics: ICC Profile reads "Phase One Effects No
   color correction" and Curve reads "Linear Response" (as in the picture of
   step 2).
3. Tick the recipe **ChromIQ profiling TIFF** (only that one) and press
   **Export**. It writes the TIFF into a sub folder "ChromIQ profiling", named
   like the photo.
4. Go on with part B in ChromIQ.

Good to know:

- The style stores the curve under the name of the camera it was made with (a
  Canon EOS 5D). Capture One matches it by name: on a Nikon D750 photo it set
  Linear Response as well.
- If you save such a style yourself, Capture One warns that saving the ICC
  profile and the curve in a style is not recommended. For this one purpose
  it is what you want.
- White balance is not part of the style: every photo keeps its own.

### Uninstall them

- **The style:** quit Capture One and delete `ChromIQ profiling.costyle` from
  Capture One's Styles folder, on a Mac
  `~/Library/Application Support/Capture One/Styles`. Start Capture One
  again: ChromIQ profiling is no longer listed under Custom Styles (checked
  on a Mac with Capture One 16.9.2).
- **The recipe:** quit Capture One and delete `ChromIQ profiling TIFF.xml`
  from the Recipes folder above.
- **The profile:** quit Capture One and delete the .icc file from
  ~/Library/ColorSync/Profiles.

---

See also: the [FAQ](../FAQ.md), and the [camera guide](camera-profiles.md)
for making and photographing the chart.
