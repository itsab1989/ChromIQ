# A camera profile from a chart you make yourself

**Valid from ChromIQ 4.3.108.** Pictures of ChromIQ 4.3.104 to 4.3.108 on a Mac,
English interface. Since 4.3.107 the usage scenario is a dropdown list. (The version shown in a picture's corner may be older; where
4.3.106 behaves differently, the picture was taken again.)

ChromIQ can make a profile for your camera from a chart you print on your own
printer and measure with your own instrument. The camera photographs the chart,
ChromIQ compares the photo with the measurement, and builds:

- an **ICC profile**, for programs that take an ICC input profile. It fits
  pictures made the same way as the one it was built from: use it in your
  scanning software, Photoshop or any other colour-managed program that takes
  an ICC input profile for such pictures;
- and, if you like, a **DCP camera profile** (DNG Camera Profile, Adobe's
  profile format for raw photos), for Adobe Lightroom, Adobe Camera Raw (in
  Photoshop and Bridge) and RawTherapee. Capture One does not use DCP files:
  it uses the ICC profile.

The scanner and camera window works the same way for a camera as for a
scanner (ArgyllCMS reads camera and scanner targets the same way): wherever
ChromIQ says "scan", a photo of the chart works just the same. A bought camera
target works too: see part I.

Which one your raw program needs, and how to install it, is in part H and in
the guides for [Capture One](capture-one.md) and
[Lightroom and Camera Raw](lightroom-camera-raw.md).

**About the pictures.** We have no printer, camera or instrument where the
pictures are made, so the chart photos, the raw files and the measurements are
**simulated**, worked out from the chart file. The windows, buttons and log
lines are exactly what the app shows.

---

## A. Switch on the options

1. Open **Preferences** (the sliders icon at the top right) and its **Beta**
   tab.
2. Tick **"Camera profiles (beta)"**. This one switch turns on everything in
   this guide: the measured frame and the centre cross for camera charts, the
   light check, the light fall-off and lens corrections with the lens
   database, ChromIQ **reading raw files** (CR2, NEF, ARW, DNG…) for DCP
   profiles for Lightroom, Camera Raw or RawTherapee, and the printer profile
   measured with a camera ([its own guide](printer-profile-with-camera.md)).
   Its (i) explains each part.

   ![Preferences, Beta: Camera profiles](images/camera/en-01-prefs-beta-camera-profiles.png)

3. A window explains what the option means. Read it, and click
   **Turn it on**. The orange line "Takes effect after you restart ChromIQ."
   appears, and the lens database under the switch.

   ![Preferences, Beta: Camera profiles ticked](images/camera/en-02-prefs-beta-camera-profiles-ticked.png)

4. Click **OK**, then **quit ChromIQ and start it again**.

Until ChromIQ 4.3.107 these were three switches ("Frame for camera photos",
"DCP camera profiles in the scanner and camera tool" and "Printer profile
measured with a camera"). If any of them was on, "Camera profiles" is on
after the update. If your ChromIQ has no such switch, these features are
already part of ChromIQ: skip this part.

---

## B. Make the chart, with the frame and the centre cross

1. Tab **1. Create Chart**, button **MANUAL**. Type a name for the project
   (here "Camera-Guide").
2. **The frame and the cross need the ChromIQ layout engine.** Scroll down to
   **"Use the ChromIQ layout engine instead of printtarg"** and make sure it is
   **ticked** (it is, on a new installation). While it is unticked, the frame
   and the cross are not offered. (For the i1iO 2, i1iSis, FD-9, CR30 and
   Barbieri charts ChromIQ always uses its layout engine, so they are always
   offered there; for strip readers of the DTP family they are not offered.)

   ![The engine box unticked: no camera group](images/camera/en-03-engine-box-unticked.png)

   With the box ticked, the group **"Camera and scanner targets"** appears, with
   **"Frame for camera photos:"** (Off to begin with) and **"Centre cross of
   white and black patches"**:

   ![The group Camera and scanner targets](images/camera/en-04-camera-group-shown.png)

   If you untick the engine box later, the frame is set to Off and the cross
   is unticked, and the log says so: printtarg cannot lay them out.
3. Open the frame list. It has three choices:

   ![The frame choices](images/camera/en-05-frame-choices.png)

   * **Off**: no frame.
   * **Measured edge patches, white and black**: the patches all around the
     page are white and black in turn, in fixed places, and your instrument
     measures them with the others.
   * **Measured edge patches with greys**: the same, with white, black and a
     middle grey in turn.
4. Choose a frame, and tick the centre cross if you want it (a row and a column
   of black patches across the middle, with white patches on them). The
   **Chart layout information** at the bottom right shows what they take: here,
   on an A4 page for the i1Pro, **525 patches, of which 88 are edge patches and
   41 centre cross patches**. With "Auto patch count" on, they are taken out of
   the 525; if you set the patch count yourself, they come on top, and the chart
   gets another page if they no longer fit.

   ![Frame with greys and the centre cross](images/camera/en-06-greys-frame-and-cross.png)

5. The **(i)** buttons explain each choice in detail:

   ![The (i) of the frame](images/camera/en-07-info-frame.png)

6. Click **GENERATE CHART**:

   ![The generated chart](images/camera/en-08-chart-generated.png)

The same frame and cross also serve a printer profile measured with a
camera: see [its guide](printer-profile-with-camera.md), part B.

---

## C. Print, measure, photograph

1. Tab **2. Print Chart**: print the chart like any printer-profiling chart.

   ![The Print Chart tab](images/camera/en-09-print-tab.png)

   **Colour management on or off?** For a camera chart both work, because the
   reference is the measurement of the printed sheet (step 2), not the colours
   in the chart file. Printed with colour management off, as above, the chart
   uses the whole range of colours your printer can make. Printed through the
   ICC profile of your printer and paper, the patches come out nearer the
   colours ChromIQ planned, with truly neutral greys, but the most saturated
   colours are pulled in to what the profile allows. Choose one, and always
   measure the sheet you actually photograph.

2. **Measure the printed chart with your instrument** in tab **3. Measure**, as
   usual. This measurement is the reference for the camera profile, frame and
   cross included.
3. **Photograph the sheet**:
   * **Even light**, no glare, no hot spot, with the light you will really use
     (daylight, studio flash, and so on): a camera profile is valid only for
     the light you shot under. Two lamps, one on each side at 45°, are a good
     start.
   * **The chart in the middle of the picture, square-on, filling about half of
     it or less.** A normal or slightly long lens (about 50 to 100 mm on a
     full-frame camera) at about f/8 works well. With
     a good macro or normal lens at f/5.6 to f/8 the chart may fill more, up to
     about 80 %. With a zoom, a wide-angle lens or a lens that relies on
     correction in the camera or in software, keep it smaller.
   * **Exposure**: the white patches bright but not clipped. The light check
     (part D) aims for about **235** out of 255 and accepts **180 to 242**.
   * **Shoot raw.**
4. **White balance: it depends on which file you give ChromIQ.**
   * **A TIFF you make yourself** (from the camera, or from a raw program): its
     white balance goes into the profile. Set a custom white balance on the
     camera from a neutral grey or white card, held where the chart is and in
     the same light; or set it in the raw program from a photo of that card
     before you export the TIFF. Convert neutrally: best linear (no tone
     curve), else with the converter's standard tone curve, no creative white
     balance, no picture style, no extra contrast or sharpening, and export a
     plain TIFF. That is the camera version of turning a scanner's own
     correction off.
   * **The raw file itself, picked in ChromIQ** (part G, with the DCP option
     of part A on): the white balance
     does **not** matter for the profile. ChromIQ reads a raw file without any
     white balance, linear and in the camera's own colours, which is what a DCP
     needs. Keep a photo of the grey or white card in the same light anyway:
     you set the white balance later, in your raw program, for the photos you
     use the profile with. A custom white balance set in the camera is still
     good practice, but it does not change the raw numbers the profile is
     made from.

   The white balance tip is also in the app, in the **(i)** of "Scan or photo
   of the target" in the window of part D.

---

## D. Build the ICC profile and read the light check

1. Open the project on the measured run, then **Tools ▸ Build profile with
   scanner or camera (from a scan or photo)**.
2. Under **Create profile using**, choose **"A chart I made in ChromIQ"**,
   and under **Usage scenario**, **"A profile for my scanner or camera, for
   everyday scanning"** from the list. With the camera profiles option on
   (from 4.3.112) that entry is **"A profile for my camera, for everyday
   photos"**, the first of the camera entries; the scanner's entry, "A profile
   for my scanner, for everyday scanning", shows no camera rows. The
   **Measured chart (.ti3)** field is
   filled in from the run, and the line below it says how many patches the chart has.

   ![The window: the two choices](../issue223_howto/en-12-scanner-camera-window-choices-4409.png)

3. With the folder button of **"Scan or photo of the target"**, pick your photo
   (a TIFF, or, with the DCP option on, the raw file itself: see part G). For a
   chart with several pages,
   a Page list appears: pick the photo of each page for its page.
4. Click **AUTO ALIGN**. ChromIQ finds the chart in the picture and puts the
   green grid on the patches, also when the photo was taken at a slight angle.

   ![The photo with the grid placed](images/camera/en-11-photo-aligned.png)

5. Click **CHECK ALIGNMENT**. One result window opens. If some sample boxes
   reach over a patch edge, it names them and suggests a corner to drag and
   which way; drag it and check again.

   ![The alignment check](../issue223_howto/en-14r-result-check-clean-4404.png)

6. Click **BUILD PROFILE WITH SCANNER OR CAMERA**. The ICC profile is saved
   **next to your photo**, named "*project* scanner.icc" for a TIFF and
   "*project* camera.icc" for a raw file. For a chart with several pages, or
   several photos averaged, it goes into the run folder next to the chart; the
   log names the place. A profile of that name that was already there is
   moved into an `old/` folder beside it, into a folder with the date.

   Since 4.3.107 the profile is built without its reverse table (B2A), which
   took nearly all of the build time. It works as an input profile in
   Capture One, RawTherapee, Photoshop and macOS Preview; only converting a
   picture INTO the camera profile needs the reverse table. If you need that, tick **"Also build the
   reverse table (B2A)"** under Advanced > Expert Options before you build;
   the build then takes minutes (from a raw file, half an hour or more), and
   the log says so.
7. **The light check.** While reading, the log writes a few lines about the
   photo, and says them again at the end. On this simulated photo, made too
   dark on the left and with a blue cast on purpose, it says:

   ![The light check of a photo with uneven light and a blue cast](images/camera/en-12-light-check-cast.png)

   What the numbers mean:
   * **The white patches** of the frame, on a scale of 0 to 255: the lowest,
     the highest and the average. **The light was uneven** when some are more
     than 3 away from their average; the log says which side was brighter.
   * **Exposure**: the white average should be between **180 and 242**, ideally
     about **235**.
   * **Neutral whites**: their red, green and blue within **3** of each other.
     Otherwise the log says which way they lean, and how to set the white
     balance.
   * **The middle grey** (with the greys frame): about **128**, give or take
     20, or about a fifth of the whites in a photo converted linear.
   * **With the centre cross and the frame**: whether the middle and the edge
     of the sheet got the same light. (With the cross alone, its white patches
     are judged like the frame's.)
   * For a **raw file** read by ChromIQ, only the evenness is judged (within
     3 % of the average, as raw values are not on the 0 to 255 scale): exposure,
     white balance and middle grey limits are meant for a converted photo.
   * **A small standard target without a frame**, such as a 24-patch
     ColorChecker Classic, cannot show how even the light was. Photograph it
     twice, the second time turned round by half a turn (180°), and compare
     its white patch in the two photos: they should be within 3 of each
     other (on the 0 to 255 scale). Or photograph two targets side by side.
   * A TIFF that carries **its own colour profile** (a Capture One export, for
     example) is judged on the sRGB scale: ChromIQ first turns its values into
     the values an sRGB photo would have for the same light, and says so.

---

## E. Light fall-off and lens distortion corrections

With the camera profiles option on, a group titled **"For camera photos"** appears
right below "Scan or photo of the target". It holds the rows meant for photos
taken with a camera. Since 4.3.112 it is shown only with the three camera
entries of **Usage scenario** (and while no scenario is chosen); the scanner
entries do not show it and do not use its settings. The first two are
**"Lens distortion"** and **"Light fall-off correction"**. Both start at **Off**: then the profile is built exactly
as without them.

![The group “For camera photos”](../issue223_howto/en-h01-camera-only-group-4409.png)

**Lens distortion.** A lens bends straight lines a little, most towards the
edges of the picture.

* **From the chart**: ChromIQ measures the bend on the rows of patches of the
  chart itself. Works for any photo, TIFF or raw.
* **From the lens database**: only for a raw photo whose lens is in the lens
  database.

![The distortion choices](../issue223_howto/en-h04-lens-list-4405.png)

With "From the chart", the preview shows **the straightened photo** and the
grid is fitted to it again; the colours are read from the straightened photo.
Your photo file is never changed. Click CHECK ALIGNMENT again afterwards.

![The straightened photo](../issue223_howto/en-h05-straightened-4407b.png)

**Light fall-off.** Most lenses, and many lights, give the corners less light
than the middle; a patch in a darker corner then reads darker than it is. This
correction evens the light out **before** the profile is built.

* **From the frame and centre cross**: a smooth surface through their white
  patches. Nothing extra to photograph.
* **From a photo of a plain white sheet**: more exact. Right after the chart
  photo, without moving the camera, the light or the zoom, lay a plain matte
  white or light grey card where the chart was (covering the whole chart) and
  take a second photo; pick it in the **"White sheet photo"** row.
* For a raw photo also **From the lens database**, and **Lens database, then
  frame and centre cross**.

![The fall-off choices for a raw photo](../issue223_howto/en-h10-fall-off-list-raw-4405.png)

The log says how much the light fell off towards the corners, in % and in EV
(1 EV less is half the light):

![The fall-off line in the log](../issue223_howto/en-h07-fall-off-log-4407b.png)

Better light and a lens closed to about f/8 are still the best cure: no
correction brings back detail that was too dark or clipped.

The **lens database** is the Lensfun project's (<https://lensfun.github.io>,
CC BY-SA 3.0). In **Preferences > Beta**, below "Camera profiles (beta)",
**UPDATE LENS DATABASE** downloads the newest copy and **OPEN LENS FOLDER** is
for your own Lensfun lens files.

![The lens database in Preferences](../issue223_howto/en-h20-prefs-lens-database-4405.png)

---

## F. The colour fringes hint (TCA)

Towards the edges of the picture every lens shifts red and blue a little
against green (lateral chromatic aberration, TCA). On small patches that
shift can reach into the part of a patch that ChromIQ reads.

For a **raw photo whose lens the lens database knows with TCA data**, ChromIQ
checks every patch, and when some are too small for the lens's fringes, the
log says so: how many, where, and how large the shift is against the patch.

![The colour fringes hint](images/camera/en-tca-hint-log.png)

It is **only a hint**: the profile is built as usual, and ChromIQ does not
correct the fringes. For a better profile, photograph the chart larger in the
frame, keep it away from the corners, use a chart with fewer, bigger patches,
or a smaller "Patch sample area" (at 40 % the part that is read stays about 1.6
times as far from the edge as at 60 %).

---

## G. A DCP from the raw file

With the DCP option on (part A), the same window can write a DCP next to the
ICC profile. A DCP belongs to raw files, so it has to be made from a photo that
still has the camera's own colours: the raw file itself, or a 16-bit TIFF from
another raw program that is linear (no tone curve), in the camera's own colours
and not white balanced.

1. In the **For camera photos** group, set **Profile format** to **"ICC profile and
   DCP camera profile"**. **Camera model name** is filled in from the raw file;
   **Light on the target** is the light the chart was photographed in. Leave
   "Second light from" and "Third light from" empty for a one-light DCP (their
   (i) explain two and three lights). The DCP carries the **Profile
   description** as its name, or the file name when the description is empty.

   ![The DCP rows](../issue223_howto/en-17-dcp-rows-4409.png)

2. **Pick the raw file itself** (CR2, CR3, NEF, ARW, DNG…) in "Scan or photo of
   the target".

   ![Picking the raw file](../issue223_howto/en-19-pick-raw-file-4404.png)

3. ChromIQ reads it in a separate process, with a **STOP** button. It reads it
   linear, in the camera's own colours, with no white balance. **The preview
   is white balanced and brightened** so you can see the patches and the
   grid; the profile is built from the unchanged values. ChromIQ keeps what it
   read as a TIFF in a working folder of its own while the window is open,
   never in your photo's folder, and shows that in the preview.

   ![Reading the raw photo](../issue223_howto/en-20b-reading-raw-window-4404.png)

4. Check the **camera model name** (its (i) says why it must match exactly):

   ![The camera name filled in](../issue223_howto/en-22-camera-name-filled-4404.png)

5. AUTO ALIGN, CHECK ALIGNMENT, then **BUILD PROFILE WITH SCANNER OR CAMERA**.
   The log says "DCP camera profile saved: …" and how far the DCP's colours
   are from the measured ones. **The linearity check:** when the chart has
   grey patches from dark to light, as almost every chart has, ChromIQ checks
   them. If the photo is not linear, it writes no DCP and says why in the log;
   the ICC profile is built as always.

   ![The DCP saved](../issue223_howto/en-23-dcp-saved-4404.png)

6. Two buttons appear: **INSTALL ICC PROFILE** and **INSTALL DCP (LIGHTROOM /
   CAMERA RAW)**. The [Lightroom and Camera Raw guide](lightroom-camera-raw.md)
   goes on from here.

   ![The two install buttons](../issue223_howto/en-h13-install-buttons-4405.png)

**If a raw file cannot be read** (a camera newer than ChromIQ's raw reader),
install Adobe's free **DNG Converter**: ChromIQ then uses it by itself for the
photos it cannot read. Or choose a newer LibRaw in **Preferences ▸ Paths**,
under "Raw photos".

![Preferences, Paths: Raw photos](../issue223_howto/en-24-prefs-paths-raw-photos-4404.png)

---

## H. Which profile for which raw program

| Program | Profile | How |
|---|---|---|
| Lightroom Classic, Lightroom, Camera Raw (Photoshop, Bridge) | **DCP** | [Lightroom and Camera Raw guide](lightroom-camera-raw.md) |
| RawTherapee | **DCP** | Color tab, Input Profile, Custom, pick the .dcp. The ICC built from the raw file does not fit RawTherapee: its manual asks for an ICC profile made with white balance applied. |
| Capture One | **ICC**, built from a TIFF Capture One exported | [Capture One guide](capture-one.md) |
| darktable | neither | darktable white balances before its input profile; use its own color calibration module with a colour chart instead ("extracting settings using a color checker" in its manual). |

The short version is in the app too, in the **(i)** next to "Profile format":

![The (i) of Profile format: the raw programs](images/camera/en-20-info-raw-programs.png)

---

## I. A bought camera target, and what to expect

* **A bought target** (an X-Rite ColorChecker, an IT8 and so on): in the
  scanner and camera window choose **"A standard target I own (IT8,
  ColorChecker…)"**, pick its type from the list and load the reference data
  file that came with it in **"Target reference data"**. Photograph it as in
  part C.
* **Profile type:** keep it on **"Shaper + matrix"** for a small target like a
  24-patch ColorChecker; a LUT needs a target with many patches.
* **What a camera profile is:** it applies to that camera under that light. A
  camera is not a colorimeter, so treat the profile as a very good
  approximation: great for consistent studio or repro work, less so across
  mixed lighting.

---

See also: the [FAQ](../FAQ.md).
