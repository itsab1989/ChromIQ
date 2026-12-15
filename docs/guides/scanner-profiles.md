# Scanner profiles, and a printer profile measured with the scanner

**Valid from ChromIQ 4.3.107.** Pictures of ChromIQ 4.3.104 and 4.3.107 on a
Mac, English interface; the window works the same in 4.3.107. Since 4.3.107
the usage scenario is chosen from a dropdown list (before: three round
buttons); the pictures of the window's top show the list. The scans and
measurements in them are **simulated**, worked out from the chart file.

Everything happens in one window: **Tools ▸ Build profile with scanner or
camera (from a scan or photo)**. It has three **usage scenarios**:

1. **"A profile for my scanner or camera, for everyday scanning"**: a profile
   for your scans.
2. **"A profile for my scanner, so it can stand in for a measuring
   instrument"**: a profile made to read printed charts as exactly as possible.
3. **"A profile for my printer, measured with this scanner"**: a printer
   profile from a scan of a printed chart, with the scenario 2 profile as the
   instrument.

With **Preferences ▸ Beta ▸ Camera profiles (beta)** on (from 4.3.112), the
list tells scanners and cameras apart: the first entry reads **"A profile for
my scanner, for everyday scanning"** (it works as before), and three camera
entries follow the three above, starting with **"A profile for my camera, for
everyday photos"**. The scanner entries then show none of the rows of the
group **"For camera photos"**.

You choose one from the **Usage scenario** list near the top of the window,
right below **Create profile using** (which comes first, because where the
target comes from decides which scenarios are possible):

![The Usage scenario list](../issue221_howto/s221-02b-usage-scenario-list-4407.png)

The (i) of "Usage scenario" explains all three and the order to do them in:

![The (i) of Usage scenario](../issue221_howto/s221-03-usage-scenario-info-4407d.png)

## Before you start

- Make a chart in **1. Create Chart**, print it and **measure it with your
  instrument** in **3. Measure**. That measurement is the reference.
- **You do not need Tools ▸ Create scanner or camera target** for a chart made
  in ChromIQ: the window makes the `.cht` and `.cie` files it needs by itself.
- **Scan** the printed chart with every automatic correction of the scanner
  software switched off: no colour balance, no auto-levels or curves, no
  sharpening, and no scanner ICC profile applied. 48-bit RGB (16 bit per
  channel), saved as an uncompressed TIFF; 300 to 600 ppi is plenty. Clean
  the glass and the chart, lay it flat and square. The (i) of "Scan or photo
  of the target" has the full list.

## Scenario 1: a profile for your scans

1. Open your project on the run you measured, then the tool. The **Measured
   chart (.ti3)** field is filled in from the run.

   ![The chart filled in from the run](../issue221_howto/s221-02-window-chart-filled-4409.png)

2. Pick your scan with the folder button of **"Scan or photo of the target"**.
   For a chart with several pages, a Page list appears: pick the scan of each
   page for its page.
3. Press **AUTO ALIGN**, then **CHECK ALIGNMENT**, and drag any corner that is
   off.

   ![The scan with the grid placed](../issue221_howto/s221-05-scan-aligned-4407b.png)

4. Press **BUILD PROFILE WITH SCANNER OR CAMERA**. The profile is saved next to
   your scan as "*project* scanner.icc" (for a chart with several pages, or
   several scans averaged, in the run folder next to the chart; the log names
   the place). A profile of the same name that was already there moves to an
   `old/` folder beside it, into a folder with the date, and the log says so.

   ![Scenario 1 built](../issue221_howto/s221-06-scenario1-built-4407b.png)

   Since 4.3.107 a scanner profile is built without its reverse table (B2A),
   which makes the build much faster. Your scanning software uses only the
   forward table; tick **"Also build the reverse table (B2A)"** under
   Advanced > Expert Options only if you want to convert pictures INTO the
   scanner profile.

5. **INSTALL PROFILE** copies it into your system's profile folder, for your
   scanning software.

Scan the same way every time: the profile describes your scanner at these
settings.

## Scenario 2: the scanner as a measuring instrument

Choose the second scenario under **Usage scenario** and build again from the same scan. It gets its own
name, "*project* scanner measuring.icc", so the scenario 1 profile stays.

![Scenario 2 built](../issue221_howto/s221-07-scenario2-built-4407b.png)

## Scenario 3: a printer profile measured with the scanner

1. Under **Usage scenario**, choose **"A profile for my printer, measured with
   this scanner"**. The
   window becomes **Build printer profile**, **Chart you printed (.ti2)** is
   filled in from the run, and the **Scanner profile (.icc)** row appears.
   (Until 4.3.106 a separate tick, "Profile my printer from this scan", did
   the same; it is gone, and this list is the only switch.)

   ![Scenario 3 chosen](../issue221_howto/s221-09a-scenario3-chosen-4409.png)

2. In **"Scanner profile (.icc)"**, pick the **measuring** profile from
   scenario 2.
3. Pick the scan of the printed chart again and place the grid.

   ![Scenario 3 ready](../issue221_howto/s221-09c-scenario3-ready-4404.png)

4. Press **BUILD PRINTER PROFILE**. If the run already has a measurement, ChromIQ
   asks which one the run keeps. **If you measured the chart with your
   instrument, press KEEP THE ONE IN THE RUN**: an instrument measurement is the
   better one.

   ![The question about the run's measurement](../issue221_howto/s221-q-scenario3-4404.png)

5. The printer profile is saved next to your scans.

   ![Scenario 3 built](../issue221_howto/s221-10-scenario3-built-4404.png)

A scanner is not a spectrophotometer: a printer profile measured with it is a
good approximation for the paper and inks the scanner profile was made with.
To see how close it is, compare it with a measurement of your instrument
(Tools ▸ Verify a profile (independent check)).

---

See also: the [FAQ](../FAQ.md), and the [camera guide](camera-profiles.md),
which uses the same window for photos.
