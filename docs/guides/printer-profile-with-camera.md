# A printer profile measured with a camera

**Valid from ChromIQ 4.3.107.** Pictures of ChromIQ 4.3.108 on a Mac, English
interface.

Your camera can measure a printed chart instead of a spectrophotometer. It
takes two steps:

1. **Once**, you photograph a chart that you printed on this printer and also
   measured with a spectrophotometer. From the photo and the measurement
   ChromIQ makes a **camera reference**: a profile of your camera that knows
   how it sees *your* inks on *your* paper.
2. **After that**, you can print a new chart, photograph it the same way, and
   ChromIQ measures it through the camera reference and builds the printer
   profile, as it does for a scanner. The measurement also goes into the
   chart's run, so you can build the profile again in **4. Build Profile**
   with all of its settings.

**About the pictures.** We have no printer, camera or instrument where the
pictures are made, so the chart photos, the raw files and the measurements are
**simulated**, worked out from the chart file. The windows, buttons and log
lines are exactly what the app shows.

---

## Before you start

- **What to expect.** In simulations under good conditions, a printer profile
  measured this way came within about **0.5 ΔE2000 on average**, and about 1
  to 1.5 for the worst colours, of one measured with a spectrophotometer.
  That is a **best case**. Glare, uneven light, halogen light and papers with
  optical brighteners make it worse, and a real setup will not reach it
  without care. **It is not meant for proofing or contract work.** A bought
  chart (ColorChecker, IT8) as the reference is about three times less
  accurate (part I).
- **RGB charts only**, as for a printer profile measured with a scanner. A
  CMYK chart is refused with a message.
- **You need a spectrophotometer once**, for the reference chart (part B).
  After that, the camera can measure further charts with the same inks.
- **Your camera reference is valid for one camera, lens and light**, and for
  the printer, inks and paper of its chart. ChromIQ warns when a photo
  differs, but it cannot check everything.
- **A camera that saves raw photos** (CR2, CR3, NEF, ARW, DNG and so on), a
  lens of about 50 to 100 mm at f/8, and **steady light**: daylight, a flash,
  or two LED lamps with high colour rendering (CRI 90 or more) at 45° to the
  chart. Halogen lamps work, but less well.
- How to photograph a chart well is in the guide
  [A camera profile from a chart you make yourself](camera-profiles.md)
  (parts D to F: the light, the light check, the white sheet). How the
  scanner window works, step by step, is in the guide
  [Scanner profiles](scanner-profiles.md). The camera works the same way as
  the scanner there.

---

## A. Switch it on

If your ChromIQ has no such switch, the feature is already part of ChromIQ:
skip this step.

1. Open **Preferences** (the sliders icon at the top right) and its **Beta**
   tab.
2. Tick **"Camera profiles (beta)"** (until ChromIQ 4.3.107: "Printer profile
   measured with a camera (beta)"). Its (i) says what it does and what to
   expect; its part 3 is this feature.

   ![Preferences, Beta: Camera profiles](images/camera-printer/en-01-prefs-beta.png)

3. A window explains what the option means, with the limits above. Read it,
   and click **Turn it on**.

   ![The window that asks before the option is switched on](images/camera-printer/en-02-consent.png)

4. Click **OK**, then **quit ChromIQ and start it again**.

The same switch also turns on the frame for camera photos and the centre
cross, the lens corrections and DCP camera profiles
([camera guide](camera-profiles.md)). This guide uses the frame and the
cross: with them ChromIQ straightens the lens and evens out the light from
the photo itself.

---

## B. Make and measure the reference chart

1. Tab **1. Create Chart**: make a chart for this printer with **200 to 500
   patches** (fewer than 100 makes the camera reference about twice as far
   off; more than 500 adds little). In **MANUAL**, under **"Camera and
   scanner targets"**, set **"Frame for camera photos"** to **"Measured edge
   patches with greys"** and tick **"Centre cross of white and black
   patches"** (they need **"Use the ChromIQ layout engine instead of
   printtarg"**, ticked on a new installation). The frame and the cross are
   real patches, measured with the rest; the
   [camera guide, part B](camera-profiles.md#b-make-the-chart-with-the-frame-and-the-centre-cross)
   says more about them.
2. Tab **2. Print Chart**: print it **without a profile**, on the paper
   and with the inks you want to profile, as for any profiling chart. In a Windows print
   dialog, switch the printer's own colour adjustment off.
3. Tab **3. Measure**: **measure it with your spectrophotometer.** This run
   now holds the chart and its measurement (here **Run 1**).

---

## C. Photograph it

Photograph the printed and measured chart:

- the chart square to the camera, filling about half of the frame, the
  camera on a tripod;
- two lamps at about 45°, no glare on the chart (look at the dark patches
  from the camera's position);
- **raw**, at a fixed exposure: the paper white bright, but not clipped;
- if you like, right after it and without moving anything, a photo of a
  **plain white sheet** of the same paper in the same place. ChromIQ can even
  out uneven light with it a little more exactly than from the frame and the
  cross, which it uses otherwise.

Use **one fixed setup** for the reference and for every later chart: the
same camera, lens, zoom, f-number, exposure, lamps, distance and angle.
**Write it down**, and set it up the same way each time. Users of camera
measuring tools report that the results depend more on this than on
anything else.

---

## D. Step 1: teach ChromIQ your camera

1. Open your project on **Run 1** (the run you measured), then **Tools ▸
   Build profile with scanner or camera (from a scan or photo)**. With
   **"Create profile using: A chart I made in ChromIQ"** (keep it so), the
   **Measured chart (.ti3)** field is filled in from the run. If it is empty,
   pick Run 1's `.ti3` with the folder button of that row.
2. Under **Usage scenario**, choose **"A profile for my camera, so it can
   stand in for a measuring instrument"**. A short note below the
   list says what to expect; the (i) beside the
   list says more.

   ![Usage scenario: the camera reference entry](images/camera-printer/en-03-scenario-reference-4409.png)

3. Under **"Scan or photo of the target"**, pick the **raw photo** of the
   chart. ChromIQ reads the raw file in a small window, which takes a few
   seconds.
4. Press **AUTO ALIGN**, then **CHECK ALIGNMENT**, and drag any corner that
   is off, as in the scanner guide.
5. Scroll down the left column a little, to the group **"For camera photos"**
   below the photo. Under **"Light on the chart"**,
   choose the light you used. ChromIQ keeps it
   with the camera reference and warns you if a later photo looks as if it
   was taken under another light.
6. Under **"Lens distortion"**, choose **"From the chart"**. ChromIQ
   measures the lens from the rows of patches, straightens the photo (a few
   seconds) and says in the log how much it found. Press **AUTO ALIGN**
   again on the straightened photo.
7. Under **"Light fall-off correction"**, choose **"From the frame and centre
   cross"**: ChromIQ evens out the light from their white patches. (With a
   white sheet photo, choose **"From a photo of a plain white sheet"** and
   pick it instead. The camera profiles guide, part E, says more about both
   rows.)

   ![Step 1: the group “For camera photos” with the light, lens and light fall-off rows](images/camera-printer/en-04-step1-camera-only-group-4409.png)

8. Press **BUILD PROFILE WITH SCANNER OR CAMERA**. It usually takes a few
   seconds (longer from a large raw photo, or with the light fall-off and
   lens corrections); the line above the button says what it is doing.

When it is done, the log says how well the camera reference reads the
patches it was **not** made from, against your spectrophotometer:

![Step 1 done: the result line and where the camera reference is saved](images/camera-printer/en-05-step1-done.png)

- **"That is a good setup."**: go on.
- **"That is usable for everyday prints."**: it works; better light or a
  better photo may improve it.
- **"That is high"**: look for glare, uneven light or a photo that is too
  dark or too bright, and take the photo again.

The camera reference is saved in the run's **"camera"** folder (here
`runs/run1/camera/`). Run 1's own measurement and profile are not touched.
The camera reference is a measuring tool for step 2, not a profile to
install, so there is no Install button here.

---

## E. Make, print and photograph the chart to measure

1. On the bar at the top, open the run list and choose **New run** (here
   **Run 2**). Then, in **1. Create Chart**, make the chart you want to
   measure with the camera, with the same frame and centre cross, for
   example one with more patches for the final profile.
2. Print it **on the same printer, paper and inks**, again without a
   profile.
3. Photograph it exactly as in part C, with your written-down setup (and a
   white sheet photo after it, if you use one).

You do not measure this chart with the spectrophotometer.

---

## F. Step 2: measure it with the camera

1. Close the window, choose **Run 2** on the bar at the top, and open
   **Tools ▸ Build profile with scanner or camera (from a scan or photo)**
   again.
2. Under **Usage scenario**, choose **"A profile for my printer, measured
   with this camera"**. The **"Chart you printed (.ti2)"** field fills itself
   with Run 2's chart. (You can also pick a chart's `.ti2` with the folder
   button of that row.)
3. **"Camera profile (.icc)"** is filled in by itself with the newest camera
   reference of the project. You can pick another one by hand.

   ![Step 2: the camera reference filled in](images/camera-printer/en-06-step2-reference-filled.png)

   If there is no camera reference yet, the note below the choices says
   **"First, teach ChromIQ your camera"** and the button stays grey: do part D
   first.

4. Pick the chart's raw photo and align the grid, then choose the same
   **"Light on the chart"**, **"Lens distortion"** and **"Light fall-off
   correction"** as in part D (and press **AUTO ALIGN** again after the photo
   is straightened).
5. Press **BUILD PRINTER PROFILE**. ChromIQ measures the chart through the
   camera reference and builds the printer profile, which takes a minute or
   so. The profile is saved next to your photo as "*project*-printer.icc";
   **REVEAL PROFILE** and **INSTALL PROFILE** work as for a scanner.

   The log ends with **"The measurement is now part of Run 2"** and the
   light fall-off line.

The measurement becomes **Run 2's own measurement**. If Run 2 already holds
one, ChromIQ asks first, and nothing is replaced without your yes. If you
take the camera's, the earlier measurement moves to the run's "old" folder;
if you keep the run's, the camera's stays next to your photo.

Step 2 never measures into the run you made the camera reference from: if the
bar at the top is on that run, the note below the choices says **"This is the
chart your camera reference was made from"** and the button stays grey.
Choose the run of the chart you photographed.

---

## G. Build it again in Build Profile, and check it

1. If you want other settings than the window's (intents, quality, and so
   on), press **GO TO BUILD PROFILE** below **REVEAL PROFILE** and **INSTALL
   PROFILE**. The window closes and ChromIQ shows the **4. Build Profile**
   tab. The button appears only when the measurement went into Run 2: if
   you kept the run's earlier measurement, it does not appear.

   ![The Go to Build Profile button](images/camera-printer/en-08-go-to-build.png)

2. With **Run 2** chosen on the bar at the top, build the profile as for any
   run. The profile the window built stays where it is.
3. Check it: measure a few patches with the spectrophotometer and compare
   them with **Tools ▸ Verify a profile**, or print a test image through the
   profile and look at it under good light.
4. For a second pass, make a further run whose chart uses this profile as
   its **"Pre-conditioning profile (refinement)"** (in **1. Create Chart**), and measure it the
   same way. One such pass may help; further ones usually add little.

---

## H. When ChromIQ warns

ChromIQ checks the photos and the charts, and says what it finds in the
window's log, with what to do. The camera reference is still made, or the
chart still measured, unless a line says otherwise.

- **"A bought chart makes a less accurate reference"**: see part I.
- **"This chart does not show your printer's strongest colours"**: the
  reference chart is a verification chart, was printed through a profile, has
  no list of the colour values it was printed with, or has no patch at full
  ink. Use a profiling chart made in ChromIQ for this printer, printed
  without a profile.
- **"{n} patches is a small reference"** (fewer than 100 patches) or the
  line **"Camera reference: {n} patches"** (100 to 199): fewer than 200
  patches is less accurate; 200 to 500 is the sweet spot.
- **"This photo was taken differently from your camera reference"**: another
  camera, lens or light than the reference photo. Use the same setup, or make
  a new camera reference for the new one.
- **"The zoom or the aperture differs a little from your reference photo"**:
  use the same focal length and f-number for both photos.
- **"The light has probably changed"**: the paper looks a little different in
  colour than in the reference photo. Use the same lamps in the same places.
- **"This photo carries no camera information"** and **"“Light on the chart”
  is not chosen"**: ChromIQ cannot check that the photo matches the camera
  reference. Make sure it does.
- **"Your camera reference was made on another paper"**: allowed when the
  printer and the inks are the same, but not tested. A reference on the same
  paper is safer.
- **"Halogen light makes a camera measure less accurately"**: in tests the
  error was up to twice as large. Use daylight or a good LED if you can.
- **"Some white patches are too bright"** and **"The photo is quite dark"**:
  take the photo again about a third of a stop darker, or a little brighter.
- **"The exposure was evened out"**: the photo was brighter or darker than the
  reference photo, and ChromIQ evened it out. Next time, use the same
  exposure.
- **"Light fall-off correction is off"** and **"The light correction differs
  from your reference"**: use a white sheet photo, the same way for both
  steps.
- **"The patches are small in this photo"**: move the camera closer, or use a
  chart with larger patches.
- **"This paper contains optical brighteners"**: under your lamps the paper
  may glow differently than under the spectrophotometer's light, and a
  camera cannot see what the ultraviolet does. Papers with optical
  brighteners are a known weak spot of measuring with a camera: expect a
  larger error, and prefer a paper without them.
- **"Your camera reference is older than its measurement"**: Run 1 was
  measured again after the camera reference was made. Do part D again.
- **"The photo does not look like this chart"**: the colours read from the
  photo do not match the chart in the **"Chart you printed"** row. Check that
  you picked the photo of this run's chart, and that the grid sits on its
  patches (CHECK ALIGNMENT). ChromIQ asks before it builds.
- **"This run was measured with the camera"**: step 1 needs a run measured
  with your spectrophotometer. Choose that run.
- **"Run {n} is in use right now"**: a measurement or a profile build is
  running in that run. Wait until it has finished, then build again.
- **"Some colours are outside your reference"**: some patches are more
  saturated or darker than anything on the reference chart, so ChromIQ had to
  estimate them. A reference with more patches near the edges of the
  printer's colours helps.

---

## I. A bought chart instead

You can make a camera reference from a bought chart (a ColorChecker or an
IT8) under **"A standard target I own"**, with its reference file. ChromIQ
says each time that it is less accurate: the chart is printed with other
colourants than your inks, and the camera cannot fully tell them apart. In
simulations it came out about **three times less accurate** than a
reference made on your own printer. The camera reference is saved where the
window saves a scanner profile, so in step 2 pick it under
**"Camera profile (.icc)"** by hand.

---

## Next steps

- [A camera profile from a chart you make yourself](camera-profiles.md):
  more about photographing charts, the light check and the white sheet.
- [Scanner profiles](scanner-profiles.md): the same two steps with a
  scanner instead of a camera.
