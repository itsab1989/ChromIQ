# Changelog

## v4.3.139

**Your picture program can now print in black and white with the profile itself (beta), better advice for charts with short patches, and a measurement you continue later is one measurement in the reports.**

### New

- **Black and white mode (beta), a second way to print:** you can now install the black and white profile and choose it in your picture program, instead of preparing corrected copies of your pictures. The button is in the window after the build and on **Build Profile** (**Install Profile**), where the (i) next to it names the settings to use in the picture program. Please use one way or the other, never both. If you built your black and white profile with 4.3.138, you do not need to build it again.
  - **It does not work with every printer:** your printer's black and white mode must still be available while the picture program manages the colours. On a Mac with an Epson ET-8550 it was not. The corrected copies do not depend on that.
  - **How far it was tried:** calculated and compared with the corrected copies, but not printed yet. If you try it, please tell us how it went.
- **Charts with short patches:** the shorter a patch is, the more readings it needs. For strip charts that ChromIQ lays out itself, a note now tells you when "Minimum readings per patch" is too low for your patches and names a better value, or says that the patches are too short for dependable readings with your instrument. With the usual setting you will not see it for ChromIQ's own presets and Guided charts.

### Changed

- **i1Pro 2, two passes for M0, M1 and M2:** your minimum readings per patch now counts for both passes, each by its own time. A strip that was good but read quickly gets a quiet amber line with the time to aim for. No window opens, and you do not need to read it again.
- **Stopped and continued measurements:** a measurement you stop and continue later is now one measurement in the Measurement Report. Reports saved in between stay as they are. Once you have continued, they are marked "unfinished", with the number of patches read by then.
- **Pre-conditioning and your own patch set:** if you tick a pre-conditioning profile while a loaded patch set is in use, ChromIQ now asks which of the two you want.

### Fixed

- If an old chart file is locked in the Finder, ChromIQ now names it before it changes anything. Until now the old page stayed among the new ones.
- Two ChromIQ windows working on the same project no longer disturb each other while a chart is made.
- **Prepare black and white pictures:** you can quit ChromIQ on a Mac while this window is open, also while copies are being saved. In small windows its content can be scrolled.
- A black and white project with the name "Greyscale" no longer loses its profile when you rename it.
- In two lists of instruments, the short additions in brackets, such as "(patch by patch)" after CR30, stayed in English in every language. The Japanese title of the Measurement Report broke into a second line.

### Good to know

- The black and white mode is still off until you switch it on in **Preferences > Beta** ("Pictures in the printer's own black and white mode").
- The new advice for quick passes was checked with a simulated instrument and with measurements our testers had sent us, not yet on a real i1Pro 2.

## v4.3.138

**New, as a beta: better black and white prints. ChromIQ can now measure your printer's own black and white mode and prepare copies of your pictures that make up for its errors.**

### New

- **Pictures in the printer's own black and white mode (beta):** many photo printers have such a mode ("Black and White Photo", "Advanced B&W Photo"). It prints greys with hardly any colour tint, but on many papers some tones come out too dark or too light, and the usual colour profiles do not fit it. This is how ChromIQ helps:
  1. Switch it on in **Preferences > Beta** and restart ChromIQ.
  2. In **Create Chart**, click **Manual** and choose a chart from the group "Black and white mode" in the Presets list. There is one for each of the usual instruments, for A4 and Letter.
  3. Print the chart from your picture program, in the printer's black and white mode. Let it dry, then measure it as usual.
  4. **Build Profile** makes a black and white profile from it and tells you how far the greys were off.
  5. **Tools > Prepare black and white pictures** saves corrected copies of your pictures. Print those, on the same paper and with the same settings as the chart. You can come back to this weeks later, without a new chart.
- Your original pictures are never changed. You can also add colour pictures: ChromIQ turns them into black and white first.
- **How far it was tried:** on paper with one printer (Epson ET-8550) and one paper so far. Canon printers and other Epson printers have not been tried. If you try it, please tell us how it went, good or bad.

### Changed

- **X-Rite i1Pro 3, M0, M1 and M2 from one scan:** no longer a beta option. You find it in **Preferences > Measurement**, in the new group "Save M0, M1 and M2", together with the setting for the i1Pro 2. It is on ("Always") if you never changed anything.
  - If it was stored as off, it stays off. That can also happen when you only closed Preferences with OK in an earlier version. If you want M1 and M2 as well, choose "Always".
- **Windows on ARM:** Windows normally refuses the USB driver that ChromIQ installs for measuring instruments. ChromIQ now tells you so before you try, says clearly when Windows refused, and links to a guide with two ways to go on.
- **Strip reading times:** point at a strip in the preview and its bar lights up, and the other way round.
- **A verification without a finished profile:** Create Chart, Print Chart and Measure now all say the same. You can print the sheet, but measuring it waits until the run has a finished profile.
- **Light, Neutral and Dark:** if you switch while a tool window is open, the whole window follows. Buttons in Dark now use the same lettering as in the other two.

### Fixed

- **Averaged measurements** made with an i1Pro, i1Pro 2 or i1Pro 3 can be continued with "Refine / resume existing measurement" again. If you averaged with an earlier version and ChromIQ still refuses, switch the row "Spectral filter type (-F)" on and choose M0.
- **Use as Pre-conditioning** (the button in the window after a profile build) now makes new patches even if your earlier chart came from a loaded patch set or a built-in preset. Until now you got the old patches again.
- **Measure, in small windows:** the lower of the two green arrows no longer lies on the last patches of a chart with little paper below them.
- If copying a finished chart into a run fails, for example because the disk is full, the chart that was there before comes back complete.
- The first sheet of a loaded patch set shows the name of your project again.
- Number fields use the decimal mark of the language you chose in ChromIQ.
- "Preferences > Beta" and some headings in the help were shown in English in every language. They are translated now.

### Good to know

- The black and white mode is off until you switch it on. While it is off, nothing of it is shown.
- Please do not go on with a black and white project in ChromIQ 4.3.137 or older. Nothing in it gets lost, but an older version takes the chart for an ordinary one and would build a colour profile from it.
- The window for black and white pictures needs a screen about 1200 points wide or more.
- The new i1Pro 3 setting was checked with a simulated instrument, not yet with a real one. On Windows on ARM, ChromIQ's check for your kind of Windows was tried on a real one; the new windows themselves were only tried with simulated answers.

## v4.3.137

**M1 and M2 with an X-Rite i1Pro 2 are now a normal part of ChromIQ: choose M1 or M2 on the Measure tab (in MANUAL), and ChromIQ guides you through a second pass with the UV light.**

### New

- **M1 and M2 by hand with the i1Pro 2 (dual scan):** no longer a beta option. Each strip is read twice on the ruler, first with the lamp, then with the UV light, and ChromIQ works out M1 and M2 besides M0. If you do not choose M1 or M2, an i1Pro 2 measures as before.
  - The setting is in **Preferences > Measurement**: "X-Rite i1Pro 2: M1 and M2 by a dual scan", with "Only when M1 or M2 is chosen", "Always" and "Off".
  - If you had chosen "always" in the beta, it stays "Always". In every other case it starts at "Only when M1 or M2 is chosen".
  - The first time you choose M1 or M2, ChromIQ may ask **Which instrument do you measure with?**, because the USB connection cannot tell a first i1Pro from an i1Pro 2. Choose yours, and ChromIQ remembers it.
- **Keep M0 Only:** when the two passes of a strip cannot be lined up a second time, you can now keep its first pass as M0 and go on. You can add its M1 and M2 afterwards, patch by patch.

### Changed

- **Strip reading times in a dual scan:** one bar for each strip shows the second pass, with the UV light. The line below names the times of both passes. A small 1 under a bar means that it shows the first pass.
- **Strip reading times** now appear only when you read strips by hand, because that is where they help. The i1iO table and instruments that move by themselves have none.
- **Build Profile:** the list "Build from", where you pick M0, M1 or M2 for the profile, is now there whenever a measurement has M1 and M2, whatever is switched on in Preferences.
- **i1Pro 3:** the option in Preferences > Beta is now called "X-Rite i1Pro 3: keep M0, M1 and M2 from every scan". It works as before.
- **i1iO 2 table with an i1Pro 2:** a filter that this instrument does not have (a polarising filter or D65) is now refused before the start. Until now the table measured M0 without telling you.

### Good to know

- Testers have used the dual scan with real i1Pro 2 instruments in earlier versions. What is new in this version has so far run with a simulated instrument only: "Keep M0 Only", adding M1 and M2 patch by patch, and the new bars.
- A step-by-step guide with pictures: https://github.com/itsab1989/ChromIQ/blob/master/docs/i1pro2_dual_scan.md

## v4.3.136

**Renaming a project now keeps everything together, and Generate Chart tells you about a missing file before it moves anything.**

### Changed

- **A file is missing:** when a chart needs a file that is no longer there, for example a printer calibration, Generate Chart now names it before it starts. Until now your measurement could already be in the "old" folder when the chart failed.
- **Creating a new project and deleting the old one:** when Generate Chart asks you about this, ChromIQ now checks first whether the chart needs a file from the old project. If it does, nothing is deleted and you can choose what to do.
- **When a rename or a delete does not work:** a window now tells you why.
- **Device link window:** it now suggests the profile of the run you have chosen under "Profile run", and a file name that says which two profiles are joined.

### Fixed

- **Renaming a project:** Print Chart and Measure could show the chart of the last run instead of the one chosen under "Profile run". All tabs now keep the run you are working on, and the measured margins stay visible.
- **Calibration after a rename:** settings that use a file of the project, such as its printer calibration, now follow the new name. Before, the next chart could not find the file.
- **A new name, then straight to Generate Chart:** after you chose to rename the project, the button stayed pressed and no chart was made. Now ChromIQ goes on and makes it. If you start a new project instead, it opens on your saved defaults, so you can look at them before you generate.
- **Use as pre-conditioning profile:** with the calibration options on and a loaded patch set, the chart could be made with the settings of Manual, including its printer calibration, although Guided was on screen.
- **Making a verification chart:** the files for other programs that belong to your profiling chart (in the run's "exports" folder) were deleted, among them the file ChromIQ needs to import a turned i1Profiler measurement. They now stay, also when you stop a chart or it cannot be made. If a file cannot be put back, for example because another program is using it, ChromIQ keeps it and a window tells you where it is.
- **Calibration charts:** a new calibration chart cannot use the project's own calibration, because it replaces it. ChromIQ now says so before it moves any file.
- **Strip reading times:** a strip that was a little too fast could show the same time as the limit. The bars, the tooltip, the log and the summary now always agree.
- **Switching the appearance:** Preferences, help texts, questions, the Measurement Report and other open windows now take the new colours too.
- **Measure:** the legend no longer lies over the lower arrow beside the chart.
- **Bar at the top:** with a run order of your own, the name of the run is no longer cut off while there is still room for it.
- **Device link window:** opening it no longer leaves an empty project in your ChromIQ folder.

## v4.3.135

**An update for the eyes: small bars show how fast you read each strip, one click gives the chart in Measure more room, and the folder you are working in stands in one small line you can click.**

### New

- **Hide the reading details in Measure:** a small round button in the lower right corner of the chart preview hides the strip reading times, the line about your reading speed and the auto-save note, so the chart gets their room. A small badge beside it still tells you how the last strip went, and warnings still appear. It works like the button in Create Chart, and you can use it while you are measuring.

### Changed

- **Strip reading times:** each strip now has a small bar instead of a number on its side, so every strip has its place even on charts with many narrow strips. A bar that reaches the thin line took long enough, and an ✕ means: read this strip again. The strip you read last also shows its time. Point at the box to see all the times.
- **Colours:** status lines, hints and warnings now use ChromIQ's own green, amber and magenta, for example your reading speed, the margins in Create Chart and the notes in Print Chart and Preferences. The warning before printing is now easier to read in the light appearance.
- **Location being edited:** the line under "Profile run" is now small and quiet, for example "ChromIQ › My-Printer › runs › run2". Click a name to open that folder, or the folder symbol to open your ChromIQ folder. Right-click to copy the path. You can still switch the line off in Preferences.
- **No project open:** a short sentence now says what to do next. The bar no longer changes its height or moves when you open a project.
- **Building a profile:** the current step above the progress bar now has a short name in your language. The log keeps the original messages of ArgyllCMS.
- **Notes under the chart while measuring:** in a small window they are one short line. Point at the line to read the whole note.

### Fixed

- **Small windows:** in all five tabs, buttons and texts are no longer cut off or pushed into the preview, and notes no longer cover the chart. In a very small window, scroll down in the settings on the left to reach "Live preview".
- **Arrow above the strip:** in a small preview it no longer covers the first patch.
- **Page buttons under the preview:** they no longer become very narrow after you switch between the light and the dark appearance.
- **Create Chart:** two scroll bars no longer stand side by side.
- **Measurement info:** at its smallest size, the buttons no longer cover the details.
- **Check & Refine:** the result window could cut off the list of strips at both sides. It is now as wide as the list needs.
- **Reason for a failed strip:** when the very first strip of a chart failed, ChromIQ could judge its speed by the number of patches in the chart measured before.
- **Switching the appearance:** tool windows that are already open now take the new colours too.

## v4.3.134

**Windows no longer jump right after they open. The M1 and M2 readings of a measurement now have their names in the report, and the live colour check uses them.**

### Changed

- **Strips read twice by hand with the i1Pro 2 (M0, M1 and M2 from one scan, Beta):** when the whole second pass is shifted against the first, ChromIQ now says so, by about how much, and what you can do.
- **Verifying a profile built from M1 or M2:** the live colour check now compares the M1 or M2 readings, wherever the patch was read in that condition too. The card over the patch names the condition.
- **Measurement Report and "Inspect a measurement":** both now show when M1 or M2 readings belong to a measurement, and whether they cover every patch.
- **App log:** for strips read twice with the i1Pro 2, it now also holds what the ruler sensor recorded. This helps us find out why a strip was refused.

### Fixed

- **Windows and messages** now take their place before they appear, so they no longer jump right after opening.
- **Duplicate run** now copies every profile in the run's folder, also the ICC version 4 file and renamed ones, and keeps the record of how the run's profile was built. If an additional profile cannot be read, ChromIQ tells you which one.
- **"All Strips Read"** now waits until you have answered a question that is already open.
- **Measurement condition window:** the selected choice could have a different blue in the light appearance. It now has the colour of the window.
- **Bar above the chart preview:** the project name no longer touches the lower edge. The bar is as high as before, and the heading in Check & Refine matches it.

## v4.3.133

**Fixes for measuring, found by a tester with an i1Pro 2. While ChromIQ asks you about a strip, the button on your instrument no longer starts the next one.**

### Changed

- **Strips read twice (M0, M1 and M2 from one scan, Beta):** the line under the preview now says first whether your pace was good, and that it counts only clean readings.
- **Help texts:** clearer about the minimum readings when each strip is read twice, the name of an installed profile, and when a new verification is created.

### Fixed

- **Measure:** while ChromIQ asked you about a strip it had just read, for example in "Strip Read Quickly", the button on your instrument could already start the next strip behind the window. Now a press reads nothing while the question is open, and ChromIQ tells you to answer the window first.
- **Measure:** an old list of strips to read again could send a new measurement to the wrong strip, for example after you duplicated a run and measured it again. Such a list is no longer ticked by itself, and ChromIQ tells you why. Check & Refine makes a new one.
- **i1Pro 2, strips read twice (Beta):** with the instrument lights on, the white light should now also pulse after the calibration. This has not been tried on a real instrument yet.
- **Refinement:** the tick "Also use measurement data from the pre-conditioning profile" stayed on when you went on to another refined run. Tick it for each refined run where you want it.
- **Measure log:** when a strip could not be read, the log could name the strip before it.

## v4.3.132

**The everyday help has been checked and rewritten too: Getting started, the five tabs, the Tools, the reports and the file guide, in all 14 languages. In Create Chart, a run you made in GUIDED now comes back the way you left it.**

### Changed

- **Help texts:** they now say what to do first, what to choose if you are unsure, and what happens to your files. Facts that were wrong or out of date have been corrected, for example how a chart for a profile is printed, what the keys do while you measure, and which files you can safely delete.
- **Suppress left clip border:** the advice was the wrong way round. If you are unsure, switch this option off. The border then stays on the sheet, and the chart also fits a holder or a ruler board with a clip.
- **Translations:** about 240 names of buttons, lists and columns were corrected in 13 languages. The rendering intent, for example, now has one name per language.
- **Print Chart:** the notice about colour management is shorter. The reason is behind the info icon beside it.
- **Pre-conditioning profile** is now the name everywhere. In GUIDED the option was called "Refinement profile".
- **One project per printer and paper:** the help now recommends this in the same words everywhere. Use a new run to try the same paper again with other settings. Projects you already have keep working as they are.

### Fixed

- **Create Chart:** when you returned to a run made in GUIDED, a red line could ask you to press "Generate Chart" although you had not changed anything, and MANUAL could show the layout of another instrument. Now MANUAL shows the layout of the run's own chart. Values you typed yourself are kept.
  - Some runs saved with an earlier version still show the red line until you generate their chart again.
- **Create Chart:** the preview could mark the margins of a chart made in GUIDED red, although ChromIQ had chosen them itself and they fit your instrument. Now a red margin there means a real problem, for example when a sheet for the ruler board has no clip border. Values you changed yourself in Preferences, Instrument Limits still count. Your charts stay exactly as they are.
- **Create Chart:** with a chart made in GUIDED, the red line now also appears when you change the pages or the paper there, and it goes away when you set them back.
- **Verify against reference:** the explanation of the result could say that a print is lighter than the reference when it was darker. This fault did not change the ΔE numbers. ChromIQ now names the right direction, and it names a main cause (lighter, darker, lightness or colour) only when that is clearly most of the difference. The explanation also appears in your language now, it was always in English.
- **Verify against reference, with your profile chosen:** the ΔE could come out much too high or too low, because some colours were counted that your printer cannot print, and others were left out that it can. If you used your profile in this check before, please run it once more. Without a profile the numbers were right.
  - When the profile cannot print any of the reference colours, ChromIQ now says so. It used to tell you to check the patches.
- **Calibration:** when you switched to the calibration, the log called its chart a profiling chart.
- **Create Chart:** after a chart made in GUIDED, "Save as Defaults" or a changed row in Preferences > Instrument Limits could bring up the red line although nothing had changed for this chart.
- **New patch set:** with CMYK and extra inks, part of the options was hidden behind a sideways scroll bar. The window is now wide enough.
- **Update window** and the question about the measurement condition of a CxF file: tick, choice and main button now have the colour of their window.
- **Lists:** the selected row now has the colour of its window, in the Tools, in Preferences and in "Change Order". In the Neutral appearance, the last rows, headings, step numbers and frames that were still coloured no longer have a colour.
- **Soft-proof:** pictures from an iPhone (Display P3) are now shown in their real colours with "Embedded". Before, they were read as sRGB and strong colours looked duller. A picture in the HEIC format has to be saved as JPEG first.
- **All Strips Read:** the window is now always wide enough for its buttons. In Ukrainian, the green button could be cut off.

## v4.3.131

**The help for the options of ArgyllCMS, the calibration, the layout engine and the chart-reading engine has been checked and rewritten in plain words, in all 14 languages. Large sheets for the i1Pro and i1Pro 3 Plus now leave room for the strip letters.**

### New

- **Readings that are too bright:** ChromIQ now asks when patches without ink measure clearly brighter than paper can be. That usually points to a white calibration that went wrong. It asks while you measure and again before a profile is built, and you decide what happens.
- **i1Pro 3 Plus, longer strips:** new charts can use the instrument's long ruler. With "Prioritise patch size" and in Guided, a strip may now be up to 475 mm long where the sheet allows it. An A3 page in portrait then holds 256 patches instead of 144. **We have not been able to try this with a real i1Pro 3 Plus yet.** A chart you made earlier keeps its short strips; the help of "Max strip length" shows how to get longer ones there.

### Changed

- **Help texts:** they now say what an option does, when you need it and what to choose if you are unsure. Many facts were corrected on the way, for example when a calibration needs a new profile and who applies it. The guides follow.
- **i1Pro and i1Pro 3 Plus, more room at the top of large sheets:** with "Use instrument margins", the strip letters could lie on the first patches of sheets such as A3 and A2. The top margin there is now 22 mm for the i1Pro and 33 mm for the i1Pro 3 Plus, instead of 9 mm. With "Prioritise chart area", such a page holds one or two rows of patches fewer. A4, Letter, A3 landscape and 11 x 17 landscape keep their margins.
  - Charts you already have stay exactly as they are, and a chart you have measured stays valid. You may see a note that its top margin is below the instrument minimum.
  - Saved defaults and presets that use the instrument margins take the new top margin for your next chart. A new calibration chart on a large sheet can have another number of patches than before.
  - Small sheets, paper sizes you type yourself and charts with "Use instrument margins" switched off are not covered. There ChromIQ tells you when the letters lie on the patches.
  - You can still choose your own margins in Create Chart, or change the numbers in Preferences, Instrument Limits.
- **Dual scan by hand with the i1Pro 2 (Beta), red light at once:** the red light of 4.3.130 did not work on a real instrument. This version sends it in another way. It is off by default and has not been tried on a real instrument yet.
- Messages now name the button as you see it, for example START MEASUREMENT or CONTINUE MEASUREMENT.

### Fixed

- **Calibrating a "Print RGB" printer again** could swap light and dark in the new calibration.
- **Create Calibration File:** Re-calibrate and Verify now find a .cal file chosen with Browse or dropped on the window. The calibration you had is kept, and it is put back if the new one fails.
- **Create Chart:** a stored "Apply Calibration File" stays on when it is loaded.
- **Tools windows:** in five windows, for example **Average measurements** and **Read single patches**, ticked boxes and selected options were grey or black. They now have the colour of their window, like in the other tools.
- **Patch set editor:** the buttons **Create** and **Add to chart** are now magenta, like the rest of their windows.
- **Create Chart:** after a calibration, a red line could ask you to press "Generate Chart" although you had not changed anything.
- **Gamut view:** a surface resolution of 4 and "Show edge plot" now do what they say.
- **Welcome window:** the end of the guide for CMYK+N printers was cut off, and you could not scroll to it. Now you can read it to the end.
- **Translations:** about 3,000 entries in 13 languages were corrected. The same thing now has the same name everywhere.
- **Cut texts:** many labels, lists and tick boxes that were cut off in some languages or in small windows can now be read, among them **From Profile Gamut**, **Apply a device-link**, the converters for i1Profiler and the welcome window. A list entry that is still too long ends in "…", and the open list shows it whole.

## v4.3.130

**i1Profiler chart files (Beta) now also work for charts with spacers and for longer strips, and there is a new option to try in the dual scan with the i1Pro 2.**

### New

- **i1Profiler chart files (Beta):** ChromIQ now also writes them for charts with spacers up to 1 mm wide, and for strips up to 249 mm long, measured from the first to the last patch. For strips longer than i1Profiler's own row, the file gives i1Profiler slightly shorter patches. The number and the order of the patches are the same as on your sheet.
  - The note that comes with the file says what has been tried on a real instrument and what has not. The ruler of the first i1Pro only takes strips up to 238 mm.
- **Dual scan by hand with the i1Pro 2 (Beta), red light at once:** when the first pass of a strip was not read, the instrument can now flash red twice right away. After that, press the button once and read the first pass again.
  - **This is off by default and has never been tried on a real instrument.** The worst we expect is that the instrument stops answering until you unplug it and plug it in again. Strips you have already read are kept.
  - You find it in **Preferences > Beta**, with the options for the instrument's lights.

### Changed

- The help for the instrument's lights now explains what to do when the light does not change after the first pass of a dual scan: press the button once, then read the first pass again.
- **Create Chart** and the note for i1Profiler now explain why they show two slightly different lengths for the same strip.
- **Measure tab, Each patch shows:** the help now explains where the expected colour comes from, and why it can look different from the patches you have not read yet.
- **Create Chart:** the row "Patch width (in strip reading direction)" is now simply called **Patch width**. The words in brackets were wrong: the number is the width across the strip, not along it. On a honeycomb turned by 30 degrees it is the distance between two flat sides of a patch. The numbers are the same as before.
- The credits name Nelson Lau (Pharmacist).

### Fixed

- **Create Chart, Measured from Preview:** in a small window the names of the rows are no longer cut off, also in **Chart layout information**, and the help now says correctly what **Patch width** means on a chart with hexagons.
- **Create Chart:** at certain window sizes the two boxes under the preview jumped back and forth between side by side and one above the other. They stay still now.
- The message after an instrument restart now names the right box and button for carrying on with a measurement.
- The help for the page margins was missing a paragraph in eleven languages. Several other translations read better now.

## v4.3.129

**ChromIQ now finds wrong chart pages that older versions left in your projects, and it tells you when you have read the wrong strip.**

### New

- **Wrong chart pages in older projects:** projects can still hold wrong pages that ChromIQ 4.3.0 beta 4 to 4.3.127 drew for a chart file without page pictures. ChromIQ now recognises them, explains what it means for your prints and measurements, and offers to draw the right pages. The old pages are kept in the folder "old". **Print Chart** asks before it prints such pages.
- **Check for a wrong strip:** this warning now has its own box on the Measure tab and is on by default. ChromIQ asks when a reading clearly looks like another strip of the chart, and much less often about strips you have read correctly. **Retry** is the highlighted button there.
  - The old box is now called **Suppress unexpected colour warning (-S)** and covers only that warning. With the original ArgyllCMS chartread it still turns both off, and the new box does nothing.
  - On charts whose patches are not shuffled, for example calibration charts, neighbouring strips can look very much alike. ChromIQ cannot notice every mix-up there.

### Changed

- **Dual scan by hand with the i1Pro 2 (beta):** ChromIQ accepts more good second passes. Passes that do not match are still refused.
- Clearer messages when a pass of the dual scan was not read, with a tip on where to start.
- **After a reading, with averaging switched on:** Esc and the close button no longer average or build a profile. In "All Strips Read" they take you back to the measurement. In "Measurement Complete" they close the window after one reading, and with several readings the window waits for your choice.

### Fixed

- **Strip direction:** on a shuffled chart ChromIQ could, in rare cases, save a correctly read strip back to front, because another strip seemed to fit a little better. It now always uses the strip's own colours for this.
- With ChromIQ's own chart-reading engine, **"Unexpected Colour Response"** hardly ever appears for correct readings now. ChromIQ compared the expected and the measured colours for two different kinds of white light. The window also explains better what may have happened.
- **Create Chart** could set "Number of pages" to 1 and show "What is on screen is not in this run's chart yet" after a visit to Print Chart, although nothing had been changed. A run that already stored the wrong number keeps it until you correct it, or generate or restore its chart.
- **"Save and stop"** with the original ArgyllCMS chartread could start another read by itself. ChromIQ now answers chartread's questions one at a time.

## v4.3.128

**Important if you have loaded a chart file (.ti2) without its page pictures and then printed it from ChromIQ: those pages could be wrong. Please read the first point.**

### Fixed

- **Chart files loaded without their page pictures:** when a .ti2 file has no pages beside it, ChromIQ draws them again. Since 4.3.0 these new pages often had the patches in other places than the chart file says, and the same could happen with **Restore Used Chart**.
  - **Who is affected:** only sheets printed from such redrawn pages. Reading them strip by strip was mostly refused, but reading them patch by patch, on a table or in another program could give a wrong profile.
  - **Not affected:** charts you made in ChromIQ and printed right away, and sheets printed before you loaded the chart file.
  - **What to do:** load the chart file again with this version, print the new pages and measure those. Projects you already have keep the pages they were given; ChromIQ does not check them yet.
  - **From now on** ChromIQ keeps redrawn pages only when every patch is where the chart file says. If the chart carries its own layout record, you get the sheet it was first printed on. If no matching pages can be drawn, ChromIQ says so, and you can still measure a sheet you have already printed.
- **"Print grey" charts** (black ink only) made with ChromIQ's own layout came out as negatives: full black was printed as white. Please print such charts again. RGB, CMYK and all other charts were not affected.
- **After a reading, with averaging switched on:** the Return key now presses the highlighted button. Before, it could choose "Use last read only".
- Charts printed through a printer calibration are drawn through it again when their pages are missing.

### Changed

- When ChromIQ redraws the pages of a large chart, a small window now tells you so.
- Files that describe an earlier sheet, for example its scanner file (.cht), are moved to a dated folder named "old" when the new pages differ from that sheet. Nothing is deleted.

## v4.3.127

**A small release: measuring with ArgyllCMS's own chartread ends more reliably, and it helps you when a calibration fails.**

### Fixed

- **Measuring with ArgyllCMS's own chartread** (ChromIQ's own reader is the default and was not affected):
  - When a calibration does not succeed, the window **Calibration Required** comes back, tells you what the instrument reported and lets you try again.
  - Pressing **Start Calibration** very quickly no longer has no effect.
  - If chartread pauses in the middle of its output, ChromIQ waits for the rest. Before, it could miss a question or a strip that had been read.
  - If it is not clear whether something has been read, ChromIQ asks before it ends the measurement.
  - Quitting ChromIQ while **Calibration Required** is open now asks only one question.

### Changed

- **Charts for the i1iO 2 table on i1Profiler's grid:** the help now says that one A4 sheet (528 patches, M0) has been measured on a real table in both programs, and that the two agreed closely: 0.4 ΔE00 on average, 1.4 at most. Charts of several pages, and M1 or M2, have not been compared yet.
- The help for the patch error limit says more clearly which verification charts it means.

## v4.3.126

**Measure tab: the expected Lab values and the colour differences of RGB charts are now right, and readings are no longer lost when you stop with ArgyllCMS's own chartread.**

### Fixed

- **Measure tab, the box with the values that appears over a patch:** on RGB charts, the expected Lab value and the difference (ΔE) were worked out for daylight, while your instrument measures for the standard light used in printing. So the differences were wrong for all colours except black: white paper, for example, looked as if it were ΔE 15 to 18 off. Both are now given for the same light. 4.3.125 had already corrected the painted colour. Your measurements and profiles are not affected and stay as they are.
- **Measuring with ArgyllCMS's own chartread** (ChromIQ's own reader is the default and was not affected):
  - Esc and q now ask whether you want to keep what you have measured, just like Stop. In the middle of a calibration, for example, the readings could be lost without a question.
  - "Save and stop" now also saves when chartread is waiting for a calibration or an answer, or when the strip you are reading fails. If it cannot save yet, a window says so and tells you what to do, and the measurement stays open.
  - Before a calibration that is needed for saving, ChromIQ first asks you to place the instrument.
- **Explanations in grey** in the windows after building a profile or a calibration are easier to read in the light appearance.
- Several texts now say exactly what happens, among them the ones for Give Up and for stopping a measurement, and the help for printers with more than four inks.

### Changed

- **Red outline for a large difference:** the default limit is now 92 instead of 95. With the corrected differences this is as strict as before. If your limit was 95, it becomes 92; any other limit of your own stays. You find it in Preferences.
- Because the differences changed, a patch in an older project can lose or gain an outline. Your readings and the patches you confirmed are kept.
- When the box over a patch shows two different numbers, it now says why.

### For contributors

- `native/chartread_helper` can build ArgyllCMS's own chartread with a simulated instrument (`stock_chartread_sim`), for tests only.
- The demo projects for misreads and limits plan their readings on the corrected colours.

## v4.3.125

**Measure tab: the expected colours of RGB charts are painted correctly in the comparison of expected and measured. It showed most on white and grey.**

### Fixed

- **Measure tab, "Each patch shows: Expected & measured (split)":** on RGB charts the expected half of every patch except black was painted too blue. It showed most on white, which was light blue, and on greys; skin tones, yellows and pastels were off too. White is now white, and grey is grey. The box with the values that appears over a patch shows the corrected RGB values for the expected colour. Only these colours change: your measurements, the colour differences, the warnings and the profiles stay as they were.

### For contributors

- The README describes ChromIQ as it is today and no longer lists what is new in each version; that is only in this file. `scripts/capture_readme_shots.py` takes its pictures.
- `scripts/driven_instrument_proof_driver.py` simulates its readings under D50, as a real instrument measures.

## v4.3.124

**i1iO table (Beta): a measurement no longer stops because of an unusual answer from the table, and a patch only counts as confirmed after you have aimed again.**

### Changed

- **i1iO table (Beta), reading a flagged patch again:** the patch now counts as confirmed (yellow) only when you have aimed at the marks again before it is read. Read again on the same aiming points, it stays red, because a small error in the aiming would simply be measured twice. The note on the patch says why it is still red and what to do. Measuring by hand and with all other instruments is unchanged.

### Fixed

- **i1iO table (Beta):**
  - A row could stop before the arm moved, because ChromIQ only accepted the range of answers it had seen from tables so far. An unusual answer is now written to the log and the row goes on.
  - A patch confirmed on the table stays yellow after the measurement and when you open the project again, as it does when you measure by hand.
  - After Discard, the progress bar goes back to 0 and the log says that the readings were discarded.
  - The page for reporting a problem no longer speaks of saved readings when nothing was measured yet, and the last page after a lost connection names the diagnostics file only once.
  - With `-A` set to GMDI or XRDI, the white tile values stored in the table are converted to that standard for an i1Pro 2 too.

### For contributors

- i1iO table (Beta): after each page read patch by patch, the app log says where the arm stood over the patches, worked out from the page's own readings. It is only written down; nothing is corrected with it.

## v4.3.123

**Small faults fixed: cut-off texts in the Measurement Report and in small windows, wrong words after a lost connection to the i1iO table (Beta), and messages that were always in English.**

### Fixed

- **Measurement Report:** the explanation of the limit lines under the graph is shown in full. Before, only its first line could be read, in some languages not even that. In a very small window it is still shortened, and its tooltip shows the full text.
- **i1iO table (Beta), when a measurement ends early:**
  - After a lost connection, or when ChromIQ has stopped and let go of the table, the page no longer says that your readings are kept when there are none or when you have just discarded them. It says what really happened to them.
  - The amber line above the page number goes when it no longer applies. If a movement of the arm may still be waiting, it now asks you to switch the table off.
- **Small windows:**
  - The bar with "Profile run" and "Run type" makes room again when you change the run type.
  - In Check & Refine, the rows are no longer cut off in a low window.
  - Long entries in the lists under the gamut view end in "…" instead of in the middle of a letter, and the tooltip shows the full text.
- **Other languages than English:**
  - 32 messages about reading a chart and about the gamut view were always in English. They are now translated.
  - When another ArgyllCMS tool was already running, the gamut view could open an error window that was not needed. It no longer does.

### For contributors

- Driven runs of the app no longer open Finder, Explorer or file manager windows: `open`, `explorer` and `xdg-open` started as a subprocess are recorded instead.

## v4.3.122

**An i1Pro of the first generation (Rev A to D) can now measure in the arm of the i1iO 2 (Beta), and many small faults in the i1iO table's windows and in small app windows are fixed.**

### New

- **i1iO table (Beta): the first i1Pro works in the arm of the i1iO 2.** Until now ChromIQ took only the i1Pro 2 and stopped with "The instrument in the arm is not an i1Pro 2". Now it recognises an i1Pro of the first generation (Rev A to D) by itself. It uses the same charts, for profiling, calibration, verification and refining.
  - **Nobody has tried this on a real table yet.** We could test it only in a simulation. If you have such an instrument, please begin with one page of large patches, watch the first rows, and stop if anything looks odd.
  - **Patch by patch and whole rows.** If you choose whole rows, ChromIQ goes one step at a time: it reads the first row patch by patch, then one whole row near the middle, and goes on with whole rows only when that one was right. If not, it tries one more, and if that fails too it reads the rest patch by patch. That takes longer, but the readings are just as good.
  - **It is possible that the arm does not start at the first whole row.** Then a page asks you to switch the table off with its power switch. You can still save the readings you have, and continue the page later.
  - **M0 only.** This instrument has no UV light, so M1 and M2 still need an i1Pro 2.
  - **One instrument for one measurement.** The two instruments measure in slightly different colour standards (GMDI and XRGA). ChromIQ therefore does not continue, refine or average a measurement with the other one. The measurement file names its standard.
  - Nothing changes for the i1Pro 2.
- **ChromIQ asks before it merges measurements that do not belong together:** when they come from different instruments or are in different colour standards. You decide whether they are merged, and nothing is converted. This applies to Tools > Merge and to pre-conditioning data in Build Profile.

### Changed

- **i1iO table (Beta), "Sheet not moved":** when the check of a sheet with hexagonal patches fails, the page now also says that with small patches this can happen although nothing has moved. The log names every check patch, how far its colour was off and how far beside its target the arm arrived. The check itself is the same as before.
- **i1iO table (Beta): rows are named as they are printed on your sheet**, and messages about a single row speak of one row.
- **i1iO table (Beta): the table's pop-ups remember a new place only when you have dragged them there.**

### Fixed

- **i1iO table (Beta):**
  - With "Skip initial calibration (-N)", "Next step" could be refused again and again when the first calibration on the instrument's own tile had not been finished. Only ending the measurement helped. Now "Next step" repeats the calibration.
  - When a measurement cannot go on, for example after a lost connection, the windows no longer offer "Keep measuring" or say that you can carry on. They say what is possible.
  - When you end the calibration on the instrument's own tile yourself, the page no longer says that ChromIQ needs exactly one i1Pro.
- **Small windows (1000 x 740):** options in Measure, the file rows in Check & Refine, the buttons under the gamut view and the frames under the chart preview are no longer cut off. In French and Dutch, two buttons under the gamut view no longer touch.
- **"Your duplicated run is ready"** no longer speaks of a copied measurement when the run has only a chart.
- **The Device Link window is wide enough** for its longest row in German, French, Spanish and Russian.

## v4.3.121

**The i1iO table notices when a sheet with hexagonal patches slips during the reading, and the "Profile Quality Assessment" window no longer keeps the processor busy.**

### Fixed

- **i1iO table (Beta): a slipped sheet with hexagonal patches is noticed.** If the sheet slipped along the rows during the reading, by about half a patch, ChromIQ noticed nothing and saved the rows after that with wrong values. Now it compares the readings after every row and says when they fit a place beside their own better. Rows that clearly lay in their place are kept, the others are read again after you have aimed at the marks once more. The table makes no extra movement for this.
  - What it finds depends on the patch size: with 10 mm patches a slip of 4.5 mm or more, with 8 mm patches 3 mm or more, with patches of about 5.5 mm 1.5 mm or more, each in nearly every case. Smaller slips are found only sometimes or not at all.
  - It needs at least 40 readings of a chart with many different, shuffled colours. Short lists of strips to refine and calibration charts are not checked.
  - A fault in the print can look like a slip. That is why a page is refused only once. If it looks the same after you have aimed again, the readings are kept, and the window at the end says from which row on you should look at your sheet. On a sheet with print faults, a slip is sometimes not noticed.
  - All of this was tested on a simulated table only.
- **"Profile Quality Assessment" no longer uses a whole processor core** for as long as it is open. It looks the same as before.

## v4.3.120

**Windows open centred on the ChromIQ window, and the i1iO table says beforehand which readings would not be kept.**

### Changed

- **Every window opens centred on the ChromIQ window** and stays completely on its screen. About fifteen windows opened too low, too far to the left, or in the middle of the screen instead, among them Average, Merge, the Verify windows, the Measurement report, the scanner and camera window and the project name question. The i1iO table's windows still open beside the chart preview where there is room.
- **The i1iO table (Beta) reads your whole list of strips to refine, even when the chart is not completely measured yet.** Until now it read only the patches on the list that had no reading. A patch that already has a reading keeps it until the new one is saved. The window at the end says how many patches were read for the first time, how many were read again and how many patches of the chart still have no reading.

### Fixed

- **i1iO table: readings that may be wrong are no longer saved without a word.** When a row cannot be read and the reason may be that the paper lies differently, ChromIQ now says which rows before it are not confirmed yet, that reading the row again keeps them if it fits, and that they are not saved if you end the measurement. Until now "End this step" could leave such rows out without saying so, and readings of the row that failed could be saved unnoticed, also after a Stop.
- **i1iO table: a row that could not be read stays on the list** unless you press "Skip it". After "End this step" it is read again as soon as you go on. It could be left out without a word, for example when the instrument did not start at the second try.
- **The bar at the top no longer says "no measurement yet"** after a verification has been measured or imported.
- **Measure tab: the rows of "Live preview" and "Presets" no longer overlap in a small window.** They scroll when there is not enough room, and the mouse wheel does not change a setting there by accident.
- **"Add patches" and its 3D preview no longer open partly outside the screen.**
- **"All 5 patches have been re-measured successfully" no longer appears when only some of them were read again** on the i1iO table.

## v4.3.119

**The i1iO table: a smaller aiming window, "Sheet not moved" also for hexagonal charts, and a Stop that is honoured before every movement (issue 129).**

### New

- **The i1iO table (Beta) can reuse its aiming points on hexagonal charts too.** The button is now called "Sheet not moved". On a hexagonal chart ChromIQ first reads eight patches spread over the sheet, in about 30 seconds, and compares them with your earlier readings. If they match, the measurement goes on without aiming again. If not, nothing of the check is kept and you aim as usual.
- **A smaller window for aiming.** The full explanation appears at the first corner. After that a small window shows a drawing of the sheet with the corner to aim at, one short line and the buttons; the full text is behind the (i). It opens beside the chart preview where there is room, and stays where you drag it.

### Changed

- **The check on square charts reads two rows instead of one** (about 20 seconds, about 40 with the dual scan), so a sheet that was turned a little is noticed more often. A very small shift can still pass, so use the button only when the sheet has not been touched.
- **"Sheet not moved" is offered only for short lists:** up to 10 single patches (9 on hexagonal charts), or exactly one whole strip. For more, aim as usual. It is also not offered on charts whose neighbouring patches are too alike to show a shift, which is the case for the usual calibration charts. The app log names the reason.
- **The aiming windows no longer show "End measurement" and "Report a problem".** Closing the window still ends the measurement, and ChromIQ asks first what to do with what was read.

### Fixed

- **Stop on the i1iO table is looked at before every movement.** In several places the arm still made its next movement, or read the next patch or strip, after Stop had been pressed. A movement that has already started is still finished. To stop the arm at once, switch the table off at its power switch.
- **A verification chart read patch by patch on the i1iO table with the dual scan works again.** Every row failed, because ChromIQ looked for the row's M1 and M2 in the wrong folder.
- **The question that asks you to keep your hands away names the right next row** when only some patches are read again. It could name a row that was not read at all.
- **A row that you stopped is no longer left out afterwards** when its reading had failed at the same moment, and the window now says that you stopped it.

## v4.3.118

**A steadier USB connection on Windows, the i1iO table can reuse its aiming points, and a hand dual scan that recovers by itself (issues 129 and 226).**

### New

- **The i1iO table (Beta) can reuse its aiming points.** When you refine or continue a sheet that has not moved since you aimed at its marks in the same ChromIQ session, the existing question about the sheet now also offers "The sheet was not moved". ChromIQ then reads one ordinary row first, only as a check, and compares it with your earlier readings of the same patches. If it matches, the measurement goes on without aiming again; if it does not match (the sheet has moved), nothing of that row is kept and you aim at the marks as usual. The offer is never made after ChromIQ was restarted, after another sheet was on the table, or when no row of the chart can show a shift. This works for strip, patch by patch and dual scan sittings, and for calibration and verification charts.

### Changed

- **Windows: ChromIQ now installs the same USB driver as ArgyllCMS on 64-bit and 32-bit Windows** (libusb-win32 1.2.7.3), and the newer 1.4.0.2 on Windows on ARM. The 1.4.0.0 driver earlier versions installed could hold back the readings of a strip until the time ran out. If an instrument still uses an affected version, the Strip Read Failed window explains it and points to Reinstall Driver in Preferences. The app log now names the driver each instrument uses.
- **The i1Pro 2 dual scan (Beta) judges a shifted UV pass by its effect.** A second pass is now refused only when the way it lines up would change M1 or M2 of a patch by more than 0.10 dE00. Before, a stricter measure refused strips whose patches differ little in UV light even though the result would not have changed. Where too few readings allow this judgement, the earlier check is used. The refusal text no longer says you lifted or tilted the instrument.
- **The app log records the UV readings of each patch** during a dual scan, so a refused strip can be understood from the log alone.

### Fixed

- **A UV pass that never arrives no longer leads to a dead end.** The window used to offer Retry, which could never work, because the instrument gives up its position ruler after such a failure. It now offers Restart Instrument: ChromIQ saves what you have measured, starts the instrument again with a new calibration and continues at the same strip. If the instrument does not answer within a minute, ChromIQ asks whether to keep waiting.
- **"Not enough patches" no longer tells you to slow down** when you moved at a normal pace.
- **A calibration or verification chart measured on the i1iO table with the dual scan on no longer fails when it is saved.** A calibration chart is read with the lamp only, as by hand, and a verification keeps M1 and M2 in its own folder.
- **French:** "la pastille blanche" and the button names are now consistent, and many new texts in other languages were checked again.

## v4.3.117

**The i1Pro 2 dual scan works on more instruments, and clearer endings when a calibration fails (issue 226).**

### Changed

- **The i1Pro 2 dual scan (Beta) accepts more instruments.** Some i1Pro 2 units end their UV factory table one band before the daylight table (at 550 nm). ChromIQ's check of these tables was stricter than the calculation needs and refused such an instrument, so M1 and M2 stopped after the first strip. Such a band is now accepted, and M1 is worked out there with the exact limit of the same formula. Every other band, and every instrument that worked before, gives exactly the same result as in 4.3.116, and every other check still refuses what it refused. An instrument whose UV table is empty at every band while its daylight table is not is now told that it does not hold the factory data needed, instead of that the data is not in a form ChromIQ knows.

### Fixed

- **A calibration that fails at the start has its own window.** When the instrument opened but its calibration failed, also after the automatic attempts, ChromIQ showed "Nothing was measured" and then "Instrument Failed to Initialize", which blamed the cable. It now shows one window, "The instrument could not be calibrated", with what the instrument reported and what to try. A calibration that fails in the middle of a measurement ends as before, and pressing Stop during a calibration no longer brings up a failure window afterwards.
- **A good measurement no longer ends with "[ERROR] Measurement failed"** because an earlier measurement in the same session had failed. Every measurement now starts with a clean state.
- **The app log is more exact:** it names the strip timeout window by its own text, counts and logs every failed strip attempt, and the dual scan's pace line no longer contains a random value for a strip whose ruler did not move.

## v4.3.116

**i1iO table charts that i1Profiler can measure too (A4, Beta, issue 129), and clearer help when the instrument does not send a strip in time (issue 226).**

### New

- **i1iO table charts on i1Profiler's grid (Beta).** With Preferences > Beta "Also write an i1Profiler chart that matches the printed ChromIQ sheet" on, a new A4 chart for the X-Rite i1iO table is laid out the way i1Profiler 3.8.6 lays out an i1iO 2 chart (patch sizes, gaps with i1Profiler's black or paper-white bars, borders and corner marks), and ChromIQ writes the matching i1Profiler chart (.txf) with an order file and a short how-to. One print can then be measured on the table both in ChromIQ and in i1Profiler, and i1Profiler's measurement can be imported back, also from several pages. Create Chart's estimates and the patch set editor follow the same grid. A chart the grid cannot hold (for example another paper size, hexagons, a calibration chart, too few patches) keeps ChromIQ's own layout, and the chart file and the how-to say why. With the Beta off nothing changes, and charts drawn again keep the layout they were printed with.

### Fixed

- **A strip the instrument did not send in time is no longer reported as a lost connection.** When every USB failure of a strip was a timeout, the Strip Read Failed window now says to click Retry, without unplugging the instrument first, and to check the cable and unplug only if it happens again. Any other USB error keeps the old advice.
- **Such a timeout no longer gets swipe-speed advice** and no longer enters the list of strip reading times.
- **ChromIQ closes its reading helper cleanly before starting it again** when the instrument turns out to be another model than expected, instead of ending it at once, which on Windows could leave the instrument unusable for about a minute.
- **The chart-reading engine's help says what the engine changes**: the i1Pro 2's shorter wait after the lamp goes off (1.1 s instead of ArgyllCMS's 1.5 s), and the Beta options only while they are on.
- **The warning when nothing answers a key press is translated.**

## v4.3.115

**The i1Pro 2 dual scan no longer asks for a calibration that cannot help (issue 226), and two smaller fixes.**

### Fixed

- **i1Pro 2 dual scan: "calibrate again" only when a calibration can help.** When the instrument's factory data for M1 and M2 is not in the form ChromIQ knows, no calibration can change that. ChromIQ used to refuse the first strip after every calibration and ask for a new one. Now the strip is kept with M0, M1 and M2 end for that measurement, and every window says so without promising M1 and M2 later: Calibration Complete, the note before the next Start, the end of the measurement and Build Profile. The same applies to the X-Rite i1iO table's dual scan. A dark UV tile and the other cases a new calibration can mend ask for a calibration as before. Found on a real i1Pro 2 under Windows 11.
- **The log now says which check refused the factory data, with its values** (the 36 values for M1 and M2, never a serial number), so that the check can be looked at again with real instruments.
- **The window for a fully measured chart no longer speaks of a profile when none was built from that measurement.** It says that starting a new measurement replaces this one and that nothing is deleted. With a profile built from the measurement, the window is unchanged.
- **i1iO table: a dual scan read in rows refuses "High resolution spectral mode (-H)" before the table moves,** as patch by patch already did. The dual scan reads in the standard resolution only.

### Changed

- **The dual scan guide's "Honest limits" say what has really been tried**: several real i1Pro 2 instruments and one real i1iO 2 table.

## v4.3.114

**Windows: an instrument that works in i1Profiler but is not found in ChromIQ now gets an explanation (issue 225).**

### Changed

- **On Windows, every no-instrument window ends with one paragraph about the USB driver**: the i1Pro, i1Pro 2, i1Pro 3, ColorMunki Photo or Design and i1Studio need ArgyllCMS's own USB driver, so an instrument that works in i1Profiler may still not be found. It points to Preferences > General > ArgyllCMS Binaries > "Instrument drivers...", and says that i1Profiler cannot use the instrument while that driver is installed. This is in the Measure tab (every run type) and in Read single patches. On macOS and Linux the windows are unchanged.
- **The FAQ has a new section, "Measuring instruments"**, with the steps.

### Fixed

- **ArgyllCMS's "No instrument at port 1" now opens the no-instrument window.** Argyll prints it when it finds no instrument at all, which is what happens on Windows when the instrument uses the manufacturer's driver. Read single patches used to end the session without saying why, and the Measure tab only showed it when ChromIQ's own reader reported it. Found on a real Windows 11 machine.
- **The Measure tab's no-instrument window is reached again from ArgyllCMS's own chartread** ("Unknown, inappropriate or no instrument detected"), as before July.
- **A "no instrument" from ChromIQ's own reader can no longer end a working session after the switch to ArgyllCMS's chartread** that did find the instrument.

## v4.3.113

**Read single patches: the colour of the light without the ambient head.**

### New

- **An i1Pro or i1Pro 2 sold without the ambient light head (for example the EFI ES-2000) can measure the colour of the light through a homemade diffuser.** ArgyllCMS reads from the instrument that it has no ambient mode and refuses it. ChromIQ then asks once whether you want to lay a piece of plain white PTFE over the measuring opening instead; if you do, it remembers that and reads the light in Emissive mode. The light list shows the colour temperature and Ra as approximate values (≈) and no lux, because how much light a homemade diffuser lets through is not known; the note about the light for judging prints speaks about the colour temperature only. The CSV leaves lux empty for these readings and says how they were measured. "Stop using the homemade diffuser" in the window takes the answer back. Every other instrument and mode works exactly as before.

## v4.3.112

**The scanner / camera window: every usage scenario laid out the same way, and a separate everyday entry for the camera.**

### Changed

- **With Preferences > Beta "Camera profiles (beta)" on, the scanner and the camera each have their own everyday entry**: "A profile for my scanner, for everyday scanning" and the new "A profile for my camera, for everyday photos", first of the camera entries. The "For camera photos" group (light on the chart, lens distortion, light fall-off correction, DCP) now shows only in the three camera entries, and only they build with it. Raw files and the light check stay available in the scanner entries. With the Beta off the list is unchanged. The (i) text of the Beta switch in Preferences describes the new entry.
- **Each camera entry has its own line under the title**, and with the Beta on the scanner entries have a scanner-only line.
- **A camera entry stays chosen when you switch to "A standard target I own"** (for example a ColorChecker) and back.

### Fixed

- **Every usage scenario lays its rows out 10 px apart**: no more large gaps under the chart field, no squeezed or stretched rows in the camera entries, no cut-off browse buttons, and the (i) in "The (i) above says more" no longer ends a line.
- **The camera measuring-instrument entry no longer shows the camera printer's line under the title**, and the scanner printer's note no longer appears in the camera entries.
- **Picking a measuring-instrument or printer entry takes back the patch-count lines in the log** that no longer apply, and the measuring-instrument entries say what they set.
- **A camera entry saved as default is kept when Save as Defaults is pressed with the camera Beta off.**

## v4.3.111

**The ColorMunki / i1Studio dial picture is redrawn closer to the instrument.**

### Changed

- **The dial picture in the calibration and measuring windows now shows all four positions the way the i1Studio prints them**: the ambient sun at twelve o'clock inside the body, the projector mark at three, the calibration gear and the measuring target, all the same size and the same distance from the ring. The position you need is green. In 4.3.110 the sun sat above the body. The picture is used in every window that shows the dial (Measure tab and Read single patches).
- **Read single patches says what it measures in Mode "Ambient (light)"**: the line under the title reads "Measure the light you look at prints in, and save its brightness and colour temperature." and goes back to the patch line in the other modes.

### Fixed

- **The marks of the dial picture no longer touch the pointer or the outline at 100 % screen scaling** (Windows and Linux without scaling).

## v4.3.110

**Read single patches measures the light you look at prints in (issue #224).**

### Changed

- **Mode "Ambient (light)" in Read single patches now shows what it measures.** It always ran ArgyllCMS `spotread -a`, but threw away the brightness and colour temperature and put the reading into the patch table as if it were a paper patch. Light readings now go into a list of their own in the same place (Name, Time, Lux, Colour temperature, Ra), and a note under it compares the selected reading with the light ISO 3664 asks for when judging prints: about 500 lux (375 to 625), or 2000 lux for critical comparison, at about 5000 K (D50). The patch table comes back unchanged when you choose Reflective or Emissive, and each list keeps its own readings.
- **Light readings are saved as a CSV file of their own** (lux, colour temperature, Duv, the closest daylight and Planckian temperatures, Ra and XYZ), never as a .ti3. Average is off for light readings, with a tooltip saying why.
- **ColorMunki, i1Studio and ColorChecker Studio: the dial picture shows the ambient position** (the little sun at the top) when ChromIQ asks you to turn the dial for a light reading. The calibration step still points at calibration, as ArgyllCMS needs a dark calibration first. The calibrate and measure pictures are unchanged.

### Fixed

- **Brightness-only sensors (Spyder, Huey) lost their ambient readings without a word.** They now show the lux, and the colour temperature cell says why it is empty.
- **An instrument that cannot measure light ended with only "Session ended."** It now says so in plain words and names the kinds of instrument that can.
- **In Ambient mode the ColorMunki windows pointed at the measuring position.** They now point at the ambient position.
- **The i1Pro and i1Pro 2 cannot tell whether their ambient diffuser head is fitted**, and a reading without it is wrong without any error. ChromIQ now reminds you to fit it; the i1Pro 3's and the colorimeters' own refusals are put into plain words.

## v4.3.109

**The scanner and camera window asks where the target comes from first, and explains what it greys out.**

### Changed

- **Tools > Build profile with scanner or camera asks "Create profile using:" first and the usage scenario second** (Knut's forum feedback). Where the target comes from decides which usage scenarios are possible: a bought target cannot make a profile for your printer. So that question now comes first, and the list it narrows comes after it.
- **The greyed printer entry of the Usage scenario list says why it is greyed.** With "A standard target I own" chosen, "A profile for my printer, measured with this scanner" stays greyed and its tooltip explains it: a bought target was printed and measured by its maker, so there is nothing of your printer to compare the scan against, and "A chart I made in ChromIQ" also takes a chart from another program with its .ti2 and .cht files. "A profile for my printer, measured with this camera" (Beta) now follows the same rule, with its own tooltip: before, it could be picked with a bought target and left the window in printer mode behind it. The long paragraph that said the same under the two choices is gone; the (i) of "Create profile using:" still explains it.
- **Going back to "A chart I made in ChromIQ" puts the usage scenario back.** When ChromIQ moved you off a printer scenario (the scanner's or the camera's) because you chose a bought target, choosing "A chart I made in ChromIQ" again puts back the scenario you had chosen, and one short line says so. If you chose another scenario yourself in between, ChromIQ leaves it alone.
- **With Preferences > Beta > "Camera profiles (beta)" on, the rows meant for camera photos are one group, "For camera photos"**, under the photo, with one line saying they are meant for camera photos and that, for a scanner, they should be set to Off and ICC profile (what is set there is used for scans too): Light on the chart, Lens distortion, Light fall-off correction, Profile format, Camera model name, Light on the target, Second and Third light from, and DCP colour table. The rows show and hide exactly as before, and the group with them. With the Beta off the window has no new row. Saved settings, defaults and presets build exactly the same profiles as before: only where the rows are drawn has changed.

### Fixed

- **The note under "Create profile using:" kept the height of a longer text it had shown before**, which left a blank band above it (going printer scenario, standard target, ChromIQ chart, standard target again). It now takes the height of the text it shows.
- **"A profile for my printer, measured with this camera" could be chosen with "A standard target I own"**, although a bought target holds nothing of your printer to compare against. It is now greyed there with a tooltip that says why, like the scanner's printer entry.

### For contributors

- **A test that stalls leaves its native stack.** On macOS, when a test hangs or a failed test's teardown sticks, the suite records the worker's native call stack (`sample`), its child processes and open files, and keeps its newest temp folders in `~/Desktop/ChromIQ-work/gate_stalls/`, before the watchdog ends the worker (`tests/stall_watcher.py`).
- **Docs pictures are checked for private paths.** `scripts/check_doc_pictures.py` reads every picture changed since the last release (or `--all`) with tesseract and fails on a user folder path, the login name in a path, or a work folder name; the everyday tier runs it, and `scripts/gate_tier.py` reminds you when pictures changed.

## v4.3.108

**The three camera Betas are one switch, and charts with the frame for camera photos measure their blacks correctly.**

### Changed

- **The three camera Betas are one switch: "Camera profiles (beta)"** in Preferences > Beta, because all three work on the same tool, Tools > Build profile with scanner or camera. It turns on the frame for camera photos with its light check, light fall-off and lens corrections and the lens database (until now "Frame for camera photos"), DCP camera profiles and raw photos read by ChromIQ (until now "DCP camera profiles in the scanner and camera tool"), and a printer profile measured with a camera (until now "Printer profile measured with a camera"). Its (i) explains the three parts one after the other; ticking it asks first, as the printer part did. If any of the three old switches was on, the new one is on after the update, so nothing you used goes away (this also brings the two camera entries of the Usage scenario to anyone who had only the frame or the DCP switch on); with it off, ChromIQ is exactly as with all three off. Restart ChromIQ after changing it.

### Fixed

- **A printer profile measured with a camera read blacks too light on a chart with the frame for camera photos.** The frame and the centre cross put about 60 identical black and 40 identical white patches on the chart, and the camera reference was fitted to each of them as its own point, which pulled its black about 2 ΔE2000 too light; step 2 then measured every black of the printer's chart that way. Step 1 now averages the frame's and the cross's patches printed with the same values into one before the fit; which patches belong to the frame and the cross comes from the chart's own layout. Every other patch is fitted as before, the whites and blacks that targen repeats on every chart included. In a simulation with lens distortion and uneven light, step 2 came out at 0.24 ΔE2000 on average (worst one in twenty 1.45) instead of 0.34 (2.07); a chart without the frame and the cross gives exactly the same camera reference and printer profile as before. The printer profile guide now makes its charts with the frame and the centre cross, and corrects the lens and the light from them.
- **A cLUT scanner or camera profile of a chart with the frame for camera photos read too light in the blacks.** The same cause in the ordinary scanner and camera profile: colprof fitted the frame's and the cross's identical blacks one by one. A scanner or camera profile of the cLUT types now averages the frame's and the cross's patches printed with the same values into one before the fit, as the camera reference does; every other patch is fitted as before. In a simulation of a framed chart the cLUT profile came out at 0.15 ΔE2000 on average instead of 0.85 (worst one in twenty 0.42 instead of 2.69), its black at 0.4 instead of 2.0. A shaper + matrix profile is built exactly as before (its black got worse with the patches averaged), and so is any profile from a chart without the frame and the cross (with or without targen's repeated patches) or from a standard target.
- **Step 2 of a printer profile measured with a camera repeated "Light check (said again from further up)" at the end of its log with only the fall-off line under it.** The light check's own verdicts are now said again there, as in step 1, and a heading with nothing under it is no longer printed.
- **Choosing a camera entry of the Usage scenario left "Nothing is loaded yet, so ChromIQ starts from Profile type “Shaper + matrix”…" in the log**, which was said for the everyday entry when the window opened and does not hold for the camera entries (they set their own profile type, and step 2 fills in its chart at once). The line is taken back while it is all the log says.
- **Unticking "Camera profiles (beta)" hid the lens database buttons and the raw photo paths at once**, although the Beta stays on until ChromIQ is restarted. They now stay until the restart, as every other part of the Beta does.
- **The colprof command line in the scanner and camera window** shows the measurement file as a translated placeholder, and the word "scanner" of the profile's default name, which is part of its file name, untranslated in every language.

## v4.3.107

**A printer profile measured with a camera (Beta), a Usage scenario dropdown, scanner and camera profiles that build in seconds, and a fix for a crash when the scanner and camera window closed.**

### Changed

- **Usage scenario is one dropdown** in Tools > Build profile with scanner or camera, for everyone, with the same three choices as before. The window gains a row of space, and the mouse wheel no longer changes the choice by accident while you scroll.
- **Scanner and camera profiles are built without the reverse table (B2A)** in Tools > Build profile with scanner or camera, which makes a camera profile at Quality High build in under a minute (11 to 36 s for a 525-patch chart in our tests) instead of minutes, or of half an hour and more from a raw photo read by ChromIQ. The forward table, the part that turns your photos' colours into real colours, is exactly the same. Such a profile works as an input profile in Capture One, RawTherapee, Photoshop and macOS Preview; only converting INTO it is not possible. Tick the new Expert Option "Also build the reverse table (B2A)" if you need that. Printer profiles are not changed.
- **The busy counter of the tool windows counts in minutes** from one minute on ("2 min 5 s – still working").
- **Choosing a usage scenario always fills in its settings**, also over settings you saved as defaults. When you then change one of them, a short line says so, with the link "Use the scenario's settings again"; the changed settings are named in its tooltip. Opening the window still shows your saved settings, as before.
- **The "Profile my printer from this scan/photo" tick is gone**: the printer profile is one of the Usage scenario choices, as it already was in the dropdown.
- **Links in ChromIQ's windows take the window's colour** instead of the default blue, and a link inside a warning box takes the box's own colour. They are always underlined.

### New

- **Printer profile measured with a camera** (Preferences > Beta, "Printer profile measured with a camera", off by default). Two new entries in the Usage scenario of Tools > Build profile with scanner or camera, built like the scanner path: first teach ChromIQ your camera with a photo of a chart printed on your own printer and measured once with your spectrophotometer ("A profile for my camera, so it can stand in for a measuring instrument"), then photograph further charts and build their printer profile ("A profile for my printer, measured with this camera"). The measurement also goes to the chart's run, so you can build the profile again in Build Profile. The window says how well the camera did on patches it was not taught on, warns about halogen light and about a reference on another paper, never writes into the run the camera was taught on, and refuses CMYK charts for now. Guide: docs/guides/printer-profile-with-camera.md.

- **A long scanner or camera build says so in the log**: when the reverse table is built at Quality High or Ultra, one line as it starts and one when its slow part is running, so a quiet log does not look frozen.

### Fixed

- **A crash when the scanner and camera window closed** while it was still loading the lens database or aligning a photo in the background (macOS reported "Python quit unexpectedly"). The window now waits for its background work, however it is closed.
- **Three folder buttons in the scanner and camera window had the wrong colour** (White sheet photo, and the second and third light of the DCP Beta); they now match the others.
- **The light check repeated after [DONE]** keeps its "judged on the sRGB scale" line for a photo with its own colour profile.
- **A camera reference cannot be picked as a scanner profile** in "A profile for my printer, measured with this scanner"; the window explains where it belongs.
- **Closing the scanner and camera window in the middle of a build** ends the build it started and leaves the profile, the measurement and the old/ folder as they were.
- **The photo field says "TIFF or raw"** wherever it takes a raw photo.
- **The scanner and camera window no longer stops responding while it prepares the white sheet** for the light fall-off correction. Straightening the sheet photo for the lens correction of the "Frame for camera photos" Beta, and reading it, now run in the background, and the steps shown in the window keep moving.
- **The scanner and camera window no longer stops responding while it builds the DCP** (the DCP camera profiles Beta). The DCP is now fitted in the background with "Building the DCP…" in the window, and the DCP's lines, the Install DCP button and [DONE] follow as before.
- **The white sheet fall-off correction now also works on a plain sheet without lines** (Tools > Build profile with scanner or camera, "Light fall-off" from a photo of a white sheet). ChromIQ reads the sheet itself where scanin finds no lines to align on, and the log no longer shows scanin's failure as a warning.

## v4.3.106

**Step-by-step guides and an FAQ, a new project that starts on your saved defaults, Capture One help checked in Capture One itself, and fixes for the frame for camera photos.**

### New

- **Guides with pictures and an FAQ** on GitHub: camera profiles, Capture One, Lightroom and Camera Raw, scanner profiles (docs/guides), and 15 common questions (docs/FAQ.md). The README and the website link to them.
- **A ready-made Capture One style and export recipe** ("ChromIQ profiling", "ChromIQ profiling TIFF") in docs/guides/presets/capture-one, with how to install, use and remove them.
- **A colour fringe hint** in Tools > Build profile with scanner or camera: when a camera photo shows coloured fringes (chromatic aberration) near the edges, the log says so and how to avoid it.
- **Profile type labels** for the scanner markers, which follow the patch count, and a warning box when saved settings are loaded.

### Changed

- **A new project starts on your saved defaults** (or the factory settings) in Create Chart, Print, Measure and Build Profile, also after Close Project. The project you leave keeps its values.
- **The frame and centre cross for camera photos are offered only while the layout engine lays out the chart** (Create Chart > Manual, "Frame for camera photos" Beta). Unticking the layout engine turns them off and says so in the log.
- **The patch set editor keeps the frame and centre cross** in their fixed places: they are not listed, and survive Save As, Overwrite, a shuffle and a changed patch count.
- **Shorter help in the scanner and camera window** while the camera Betas are on, with a link to the guides; the click-by-click steps for each raw program moved to the guides. With the Betas off the help reads as before.
- **The white balance tip** now tells a TIFF made in a raw program apart from a raw file picked in the window, which is read without white balance.

### Fixed

- **Capture One help** matches what Capture One really shows: "No color correction" under Show All > Effects, "Embed camera profile" after Show All, restart Capture One, then the profile is under Show All > Other. Copy and Apply Adjustments for charts with several pages.
- **The light check on a photo with an embedded colour profile** (for example a TIFF from Capture One) is judged on the sRGB scale and says so; when the white is too bright it suggests lowering the exposure in the raw program. Untagged, sRGB and raw photos get the same messages as before.
- **Light fall-off correction reads the right tone curve** from a photo's colour profile when the profile's curves and its colour table disagree (as in Capture One's exports). This can change the correction slightly for such photos.
- **The camera help and the welcome guide no longer say that ChromIQ corrects neither lens distortion nor light fall-off** while the "Frame for camera photos" Beta is on; they name the two corrections.
- **After choosing "Keep" for a new project name,** the bar shows the new project and its run, and nothing more is written to the old project. Generate with a newly typed name no longer writes into the old project's settings.
- **Save as Defaults** stores both the Guided and the Manual value of controls that exist in both, so the saved value comes back in either mode.

### For contributors

- Drivers install profiles only into a sandbox folder, never into the real ColorSync or Camera Raw folders.
- A test that compared the whole temp folder now checks only that nothing new is left behind.

### Known issues

- The changed texts are proposed and wait for approval, as usual. They are already shown in the app.

## v4.3.105

**Lens and light corrections for camera photos in the "Frame for camera photos" Beta of Tools > Build profile with scanner or camera, a button that installs the DCP for Lightroom and Camera Raw, help for each raw program, and corner advice in Check alignment that never names a wrong corner.**

### New

- **Light fall-off correction** (in the "Frame for camera photos" Beta, Off by default). Choose where ChromIQ learns how the light falls off: from the frame and centre cross of the chart, from a photo of a plain white sheet (with an evenness check, so a sheet with a shadow or other light is refused), from the lens database, or from the lens database and then the frame and cross (the lens database ways need a raw photo of a lens with vignetting data). The patches are evened out in linear light before the profile is built, and the log says by how much, in % and in EV. TIFF photos are decoded with their own tone curve for it (sRGB when they carry none).
- **Lens distortion correction:** Off, from the chart itself, or from the lens database. The preview shows the straightened photo with a straight grid, and the grid is fitted again to the patches of the straightened photo.
- **A lens database you can update** (Lensfun, CC BY-SA 3.0) in Preferences > Beta: which copy is used, Update lens database, and a folder for your own lens files.
- **Install DCP (Lightroom / Camera Raw)** beside Install ICC profile, after a build that wrote a DCP (DCP Beta). It asks before it replaces a file. Not on Linux.
- **Help for each raw program:** Lightroom, Camera Raw and RawTherapee use the DCP. For Capture One, build the ICC profile from a TIFF exported from Capture One with no colour correction, and keep the curve at Linear Response. darktable uses its own color calibration module.

### Fixed

- **Check alignment's corner advice never names a wrong corner.** It now comes from the patch fit, and when the fit cannot tell, it says so instead of guessing. The advice is worked out without freezing the window.
- **A rare colprof stop on Apple Silicon** ("CAM clip") in the scanner and camera window: the profile is built once more without the optional reverse table. The colour transform the profile uses is unchanged.

### For contributors

- On macOS the test suite runs a headless build of ArgyllCMS (same version, checked byte for byte), so test runs no longer use up the window server's resources.

### Known issues

- The changed texts are proposed and wait for approval, as usual. They are already shown in the app.

## v4.3.104

**Fixes from the #223 guide for Tools > Build profile with scanner or camera: the camera photo preview, Auto align and Check alignment, the light check, where raw photo results are saved, and better camera photo advice.**

### Fixed

- **The raw photo preview is white balanced and brightened,** and the grid shows on any picture, light or dark.
- **Auto align fits photos taken at a slight angle.** The bottom row of the chart was refused before.
- **Check alignment keeps one result window.** It names which corners to drag and which way.
- **The light check counts all frame patches,** accepts linear photos, no longer shows lines that contradict each other, and repeats its verdict at the end.
- **Results of a raw photo (.ti3, .icc, .dcp) are saved beside the photo** and named "camera".
- **Install Profile says that the .dcp file is not installed.**
- **Buttons are greyed while a job runs.**
- **The camera photo advice is corrected:** the chart in the middle, about half the picture, up to about 80 % with a good macro lens at f/5.6 to f/8. ChromIQ corrects neither lens distortion nor light fall-off.
- **The scanner window's rows no longer overlap** (#221), and the line about the moved profile comes last in the log.
- **French texts and the Qt file dialog labels** are translated; the Open Project title and file filter too.

### Known issues

- The changed texts are proposed and wait for approval, as usual. They are already shown in the app.

## v4.3.103

**Two fixes seen in the #223 guide (the scanner and camera window's build button in four languages, and the light check's sentences in every language), and test runs no longer make macOS report a crash.**

### Fixed

- **Tools ▸ Build profile with scanner or camera: the build button no longer runs into Close.** In French, Polish, Russian and Ukrainian the build button's label was longer than its place and ran under the Close button. The label now wraps onto two lines and the row grows to hold both lines at every window size. Seen in the #223 guide.
- **The light check reads as whole sentences in every language.** The line about uneven light named its brighter side, and the white balance line its colour, by putting a word translated on its own into one sentence, which could not agree with it: French read "le côté droite". Each side and each colour now has a whole sentence of its own, in all 13 languages. The English wording is unchanged. Seen in the #223 guide.

### For contributors

- **Test runs no longer make macOS show "Python quit unexpectedly".** The tests that crash a process on purpose (the DCP raw reader's crash handling) now end it with SIGKILL, which macOS does not report. A guard test fails on any new test that would plant a reported crash.

### Known issues

- The changed texts are proposed and wait for approval, as usual. They are already shown in the app:
  - the light check's uneven-light line, now one sentence per brighter side (left, right, top, bottom), and its white balance line, one sentence per colour (M-SCAN-LIGHT-PARTS)

## v4.3.102

**Scanner window fixes from the #221 audit, two new Betas for camera targets (a frame for camera photos, DCP camera profiles), and a new run opens on your saved defaults.**

### Fixed

- **Create Chart: a run with nothing stored opens on your saved defaults.** A new or empty run showed the saved instrument and paper beside the factory patch count, optimisation and randomisation. Every row now takes what Save as Defaults stored (or the factory value when nothing was saved).
- **Tools ▸ Build profile with scanner or camera: fixes from the audit of issue #221.** "A profile for my printer, measured with this scanner" gets a default name of its own ("… scanner measuring"). A rebuild keeps the previous combined measurement with its profile. Picking a chart builds the window's working .cht and .cie in the run's cache folder and never writes over the run's own files. The chart field is filled from the run in the target bar, and file dialogs start in the run (scans in the last scan folder of that run). A stopped or failed build puts the previous measurement back. Tools ▸ Create scanner or camera target says it is not needed for a ChromIQ chart. The longer explanations moved behind (i) buttons. Thanks to jiatao99 and soul-traveller (issue #221).

### New

- **Preferences ▸ Beta ▸ "Frame for camera photos" (off by default).** Create Chart ▸ Manual can put measured white and black patches (or white, black and middle grey) in fixed places round every page, and, on its own switch, a centre cross of white and black patches. Both are laid out by the ChromIQ layout engine, so its box is ticked while one is chosen. Tools ▸ Build profile with scanner or camera then says in its log how evenly the photo or scan was lit, whether the whites are well exposed (about 235, fine from 180 to 242), whether they are neutral (red, green and blue within 3) and whether the middle grey reads about 128. These limits are proposals from the request and are not verified. Thanks to Rouli16 (issue #223).
- **Preferences ▸ Beta ▸ "DCP camera profiles" (off by default).** The scanner and camera tool can write a DCP camera profile for Lightroom, Camera Raw and RawTherapee beside the ICC profile, for one, two or three lights, with an optional colour table. You can pick the raw photo itself: ChromIQ reads it linear, in the camera's own colours, in a separate process with a Stop button, with its own LibRaw, a newer LibRaw you choose in Preferences ▸ Paths, or Adobe DNG Converter for cameras its LibRaw does not know yet. The linear TIFF it reads is kept in the run's cache folder or a scratch folder while the window is open, never in your photo folder or on your memory card, and is removed when the window closes. Thanks to Rouli16 (issue #223).
- With both Betas on, a raw photo that ChromIQ read itself is linear and not white balanced, so the light check judges only how even the light was (within 3 % of the whites' average) and says why in one line.

### Known issues

- Both Betas are new and have not been tried by testers yet. With them off, ChromIQ builds the same charts as 4.3.101, byte for byte.
- The new texts are proposed and wait for approval, as usual. They are already shown in the app:
  - the notes and log lines of the frame for camera photos (M-EDGE-FRAME-PARTS)
  - the light check lines (M-SCAN-LIGHT-PARTS), including the five lines for a linear raw photo
  - "DCP camera profile saved: {path}" and "No DCP camera profile was written" (with its reasons: no camera model name, a photo that is not linear, fewer than nine usable patches, a failed build)
  - "Two lights of this DCP are close together"
  - "Raw photo read: {file}", "ChromIQ cannot read this raw photo yet", "ChromIQ cannot read this raw photo", "This raw photo could not be read", "ChromIQ's raw reader does not load", "The LibRaw chosen in Preferences was not used", "ChromIQ could not read this raw photo", "A raw reader stopped working"

## v4.3.101

**Scanner window: a printer measurement of a run's own chart now goes to that run. Verify a profile shows its whole verdict.**

### Fixed

- **Tools ▸ Build profile with scanner or camera: the printer measurement now goes to its run.** When you measured a printed chart with your scanner to build a printer profile ("A profile for my printer, measured with this scanner"), the measurement was only saved next to the scan. The run whose chart you scanned got nothing, so BUILD PROFILE stayed greyed. Now, when the chart you pick is a run's own chart, the measurement becomes that run's measurement, and the Build Profile tab can build the run's profile from it with all of its settings. If the run already holds a measurement, ChromIQ asks first and shows both patch counts; if you replace it, the earlier one moves to the run's "old" folder and nothing is deleted. While a measurement or a profile build is going on in that run, the run is left alone and the measurement stays next to your scans. The printer profile the scanner window builds is not touched. Other charts (verification, calibration, loose copies) work as before. Thanks to jiatao99 for the report (issue #221).
- **A greyed BUILD PROFILE button now says why.** Its tip says the run has no measurement yet and how to get one.
- **Tools ▸ Verify a profile and Verify against reference: the verdict is no longer cut off.** The result arrived after the window had sized itself, so only a sliver of it was visible. The window now grows to show it (never past your screen), scrolls to it on small screens, and opens with room for its rows.

### Known issues

- The new texts are proposed and wait for approval, as usual. They are already shown in the app:
  - "The measurement is now part of Run {run} in “{project}”" (log line)
  - "Run {run} already has a measurement" (the question before replacing)
  - "Run {run} keeps the measurement it had" (log line)
  - "The run's earlier measurement has moved to this folder, and nothing in it was deleted:" (log line)
  - "Run {run} is in use right now, so this measurement was not added to it" (log line)

## v4.3.100

**Tools ▸ Verify a profile: corrected instructions.**

### Fixed

- **Tools ▸ Verify a profile: corrected instructions.** The help used to say the check chart should be printed through the profile being tested. That gives meaningless results with this check: print the chart like a profiling chart instead, with no profile applied (in a Verification run, choose "Raw" in the Colour row). The field names and tips in this window are now translated.

## v4.3.99

**Refinement with a pre-conditioning profile: several fixes, and the ChromIQ-style refinement process keeps its choice with the run.**

### Fixed

- **Refinement with a pre-conditioning profile: several fixes.** "Use as Pre-conditioning" now starts the new chart from the run you checked, not from whichever run was open. If the new run cannot be prepared, ChromIQ stops with a clear message and changes nothing, instead of moving the current run's measurement into its "old" folder. Refining again from a run that was built from combined measurements now works.
- **ChromIQ-style refinement process (Preferences, off by default): fixes.** The choice "Also use measurement data from the pre-conditioning profile" is now kept with the run, so it also counts after a restart, and Build Profile says how many patches it used. A run now always uses the profile its last build made. A duplicated run uses the same profile as the original.
- Refining a refined run keeps the patches of all earlier runs.

## v4.3.98

**CR30: a guided refinement highlights the patch to read again, and the CR30's button takes its reading.**

### Fixed

- **CR30: a refinement highlights the patch to read again.** In a guided refinement with the CR30 (after Check the profile suggests re-reading some patches), ChromIQ named the patch in the log but did not highlight it, and the CR30's button did nothing until you clicked that patch yourself. Each patch to read again is now highlighted in turn and its reading is taken as soon as you press the button. Thanks to jiatao99 for the report (issue #220).

## v4.3.97

**The i1iO table starts again when another program is only listed as connected to it, and its in-use window names the program instead of "(?)"; patch sets that are not RGB are refused with the reason, and the patch set editor no longer loads CMYK, Lab or XYZ tables as wrong RGB patches.**

### Fixed

- **i1iO table: START is no longer refused because another program is only connected to the table.** On a Mac, a program can be listed at the table's USB entry just because it looked at the list of USB devices, without ever opening the table. ChromIQ counted that as "another program is using the table" and refused START, although nothing was holding the table. Thank you to crismi2 for the report and the log on issue #129, where a program called 4D was listed this way.
  - Now only a program that has really opened the table refuses START. Then nothing is sent to the table, as before.
  - A program that is only connected is written to the app log and START goes on. The table gets exactly the same commands as when no program is listed.
  - If such a program does hold the table after all, ChromIQ's own opening finds it in use before anything is sent, and you see the "Another program is using the table" window. Before 4.3.97 that case could end with an error in the table window.
- **i1iO table: the in-use window names the program.** "Another program is using the table" always said "(?)" where the name of the program belongs. It now shows the name, for example "(4D)", both when START is refused before the table is opened and when the opening itself finds the table in use.
- **Create Chart and the patch set editor: a patch set that is not RGB is refused with the reason.** Loading a CMYK patch set, a set with other inks, a file with only measured colours (Lab or XYZ) or a file without RGB columns now says which of these it is and that only RGB patch sets can be loaded there. The patch set editor no longer calls a CMYK file "a CIE reference file".
- **Patch set editor: CMYK, Lab and XYZ tables are no longer loaded as wrong RGB patches.** "Load colour values" and "Add patches > Load colours" could read a CMYK, Lab, XYZ or spectral table with numbered rows (for example an Argyll CMYK .ti1 or a FOGRA subset) as RGB patches, with the row number as the red value. Such a file is now refused with the reason above. Plain lists of hex or RGB values load exactly as before.
- **RGB patch sets saved as UTF-16 text load in both places.** Create Chart's "Load patch set" refused an RGB CGATS file saved in UTF-16, and the patch set editor read one with numbered rows wrongly. Both now read it like any other RGB file.
- **Load patch set with no project open: its own name window, and no broken Replace.** The window that asks for the new project's name now says "New project from a patch set" and "Save the new project in your ChromIQ folder as:". When the name is already taken, it now asks for a different name. Before, it offered Replace, which only opened the existing project and wrote the new chart over its first run's chart files.

## v4.3.96

**New Guided CR30 charts no longer print the tail of the Q on the first row of patches; on 8 of the 28 pages this costs one row of patches.**

### Fixed

- **CR30 in Guided: the strip letters stay off the patches, the Q included.** Guided left room above the patches for the strip letters, but not for the tail of the Q. On CR30 charts with 17 or more strips the tail reached up to 1.4 mm into the first patch of column Q, with no warning: squares on A4 Landscape, A3+ Landscape and A2 Portrait, and hexagons on Letter Landscape, Legal Landscape and Tabloid Portrait. On A3+ Landscape with squares every letter touched the patches by about 0.2 mm.
  - New Guided CR30 and SpectroScan charts now start the patches below the lowest point of the letters, the tail of the Q included, with 0.5 mm of white in between. This is the same measure the Manual layout already uses for its warning.
  - On 8 of the 28 Guided CR30 pages this costs one row: squares on A4 Landscape 345 patches instead of 368, A3+ Landscape 950 instead of 988, A2 Portrait 1551 instead of 1584; hexagons on Letter Landscape 360 instead of 384, Legal Landscape 480 instead of 512, A3 Portrait 832 instead of 858, A2 Landscape 1760 instead of 1815, Tabloid Portrait 792 instead of 816. On the other CR30 pages the patch count stays the same and the patches sit a little lower on the page.
  - Guided SpectroScan charts keep every patch count: their letters were already clear.
  - Manual charts, built-in presets and the charts of other instruments are not changed. Saved charts are drawn again exactly as they were saved.

## v4.3.95

**The i1iO table no longer stops when its white runs out during a sitting: it goes home, calibrates and carries on; End this step keeps the good rows of a honeycomb chart after an arm or instrument failure; new i1iO honeycomb charts print their column numbers apart; new CR30 and SpectroScan charts keep the strip letters off the first row of patches; long table sittings check their moves faster.**

### New

- **App log: why a table row failed.** When a row fails on the i1iO table, its line in the app log now ends with the reason, for example `why=arrived_beside_the_target_again`. It is only written to the log and changes nothing in the sitting. If you send us a log of a failed row, this is the part we read first.

### Changed

- **i1iO table charts: column numbers on new charts.** On a zigzag honeycomb chart the column numbers were sized for the width of a patch, but they stand closer together than that, so neighbouring numbers could almost touch. New charts now print them at the size a Straight chart with the same patch size already prints (for example about 3.0 mm instead of 3.4 mm on 5.5 mm patches), never smaller than 2.5 mm. The same applies to a rectangular chart where the numbers were tight.
  - Nothing else moves: the patches, the margins, the number band and the patch count stay exactly as they were. Only the numbers are drawn smaller, in the same place.
  - Charts with enough room print their numbers as before, byte for byte, for example the default 8 x 10 chart and Straight honeycomb charts.
  - Saved charts and charts you already printed are not changed. "Use the current layout" brings a saved chart up to the new rule.
  - A size you typed yourself is always kept.
- **CR30 and SpectroScan: new charts no longer print the strip letters over the first row of patches.** Instrument Limits now has a row for each paper with Top 13 mm for the CR30 and Top 10 mm for the SpectroScan, the room the strip letters need, including the tail of a Q on charts with 17 or more strips.
  - The default left margin now leaves room for the row numbers (CR30 33.5 mm, SpectroScan 30.2 mm, except 11.2 mm on Tabloid Landscape), so a default CR30 or SpectroScan chart no longer shows the red left-margin warning. The patches sit up to 0.17 mm further right than in 4.3.94. Right and Bottom stay what the boxes showed before.
  - Saved charts and limits you set yourself are not changed.
  - The extra room at the top costs a row on most papers. Of the 56 default CR30 and SpectroScan charts in Manual (14 papers, each upright and turned, with squares and with hexagons), 33 hold fewer patches on a page than in 4.3.94, for example: CR30 squares on A4 Landscape 315 instead of 336, CR30 hexagons on A4 Portrait 338 instead of 351, CR30 squares on A3+ Landscape 900 instead of 936, SpectroScan squares on A4 Landscape 999 instead of 1036, SpectroScan hexagons on Letter Landscape 1088 instead of 1122. The other 23 keep their count.
  - Built-in presets are not changed: they do not use Instrument Limits, and all 194 build exactly as in 4.3.94. Guided charts are not changed either.
- **Long table sittings are faster.** Before each move, the table checks that the arm only goes where it has already been. That check went through every move made so far, so it got slower with every patch: near the end of a 1960-patch sitting one check could take a quarter of a second. It now looks only at the places that matter, and gives exactly the same answer for every move (compared move by move on recorded sittings).

### Fixed

- **i1iO table: the sitting no longer freezes when the white's hour runs out.** A white calibration is valid for an hour. When too little of that hour was left for the next row, the table refused the row but never asked for a new white, so the window asked for the same row again and again and nothing happened. Now the table goes home, measures a new white, finds its aims again and carries on with that row, as it already did when the instrument itself asked for a calibration.
  - The same happens when the hour runs out while ChromIQ asks you about a failed row and you answer "Read it again" or "Read it patch by patch".
  - If the same refusal should ever come back without anything in between, the window now stops and shows it instead of asking again.
  - The app log writes the same refusal three times at most, then one line with how many were left out.
- **i1iO table: End this step keeps the good rows on honeycomb charts.** After a failed row, End this step emptied every other row read on the same aims unless the page check had passed them. The page check cannot judge honeycomb charts, so on a honeycomb every row was emptied, even the 36 rows read before an arm failure (reported on issue 129). The message said "the rows read before it are kept".
  - On a honeycomb chart, rows that passed their own row check are now kept when the failure came from the arm or the instrument (for example the arm arriving beside the patch twice, a reading that failed, or a calibration problem).
  - When the failure could mean the sheet has moved, or its reason is not known, the rows are emptied and read again after the new aims, as before.
  - Rows you confirmed yourself at the row question are not kept this way, and square charts work exactly as before.
  - Nothing new is sent to the table.

### Known issues

- On honeycomb charts, a sheet lying about half a row across or about half a patch along from its aims can still pass each row's check while the readings are off. This was true before 4.3.95 and is not fixed here: there is no page check for honeycomb charts yet. It has been found with the simulated table only, not yet on a real table.
- The fixes for the white's hour and for End this step have been tested with a simulated i1iO table, not yet on a real table. Please send the app log of your first sitting.

## v4.3.94

**Charts whose patch names contain a space can now be measured, on the i1iO table and patch by patch by hand; the Measure tab draws honeycomb patches the right way round; Create Chart has a new "Target information" group for the printer, inks, paper and media; Saturated edges go up to 10; measuring large charts no longer lags; the Instrument drivers window on Windows explains the way back to the previous driver.**

### New

- **Create Chart (Manual): "Target information".** A new group, collapsed by default, for the printer, the inks used, the paper brand or type, and the media or resolution setting of the printer driver.
  - The printer list shows the printers installed on this computer first, then names you typed before; "Other printer (type its name)…" takes any other, for example one at a print shop.
  - When the chosen printer is installed and its driver lists its media types, they are offered in the Media list. On Windows most inkjet drivers do not list them, so type the setting.
  - What you fill in is printed on the lines of the clip border's Notes box. A field left empty stays a line to write on, as before.
  - Four new placeholders, {printer}, {ink}, {paper_type} and {media}, print the same values in the Sheet text, the clip border's text or the Chart Notes. While a field is empty, its placeholder is printed exactly as typed, so a text you saved before prints as it always did.
  - The values belong to the run, are kept with its chart and go into presets you save. The names you type are remembered for next time; click the × at the end of an entry, or highlight it and press Delete, to forget it. Charts and runs that use it keep it.
  - Only charts laid out by the ChromIQ layout engine have the Notes box. A chart laid out by ArgyllCMS printtarg keeps its own lines, an FD-9 chart prints none of this, and a chart made in Guided does not carry the fields.
  - With every field empty, a chart is built exactly as in 4.3.93.

### Changed

- **Patch set editor: Saturated edges up to 10.** With the colour cube off, "between" and "faces" now go up to 10 (they stopped at 5).
  - With the cube ticked, the highest value offered follows the cube size, so the patches stay evenly spaced and "Ensure unique colours" does not have to move them: 10 for cubes up to 5 per side, then 8, 7 and 6 for 6, 7 and 8, and 5, as before, for 9 and larger.
  - A saved set or preset with a higher value than its cube allows loads with the value lowered to that top.
  - Values 0 to 5 build exactly the same patches as before.
- **Instrument drivers window (Windows):**
  - It says "instrument" instead of "colorimeter" ("Connected instrument", "No instrument detected", the Zadig steps and the Zadig windows).
  - "What this changes" now describes the way back: in Device Manager, Uninstall device, tick "Attempt to remove the driver for this device", then scan for hardware changes or plug the instrument in again. It also says why "Roll Back Driver" can be greyed out.
  - Windows' security prompt shows the installer wdi_simple.exe with the publisher "Unknown". The window now says that this is expected: the installer program is not signed with a publisher certificate, while the driver it installs is.
- **Measuring is faster on large charts.** For every reading, the Measure tab went through the whole chart, about twice, and checked the chart file on disk at each patch. On a chart of 1960 patches that was about 15,800 file checks per reading; on a slow disk or a cloud folder the window could fall behind the i1iO table, so the table waited and the preview lagged. Each patch's row is now worked out once per chart, so a reading costs about 13 file checks on any chart (68 ms down to about 1.4 ms per reading on the 1960-patch chart here). The marks, the progress and the saved measurement are exactly as before.
- **Accessibility:** the buttons at the top of the main window (Preferences, Tools, Help, Open Project, Open Chart File, Close Project) now have names that screen readers can announce.

### Fixed

- **Patch names with a space** (reported on issue 129). A chart made with a strip pattern that contains a space, for example " ,0-9,@-9", has patch names like "0 22". ChromIQ split those names in two in many places, so the i1iO table stopped at the first row and the readings could not be matched to the chart.
  - ChromIQ now reads such names whole everywhere it reads a chart or a measurement file: measuring, Check & Refine, reports, imports and exports.
  - ChromIQ's chart-reading engine goes to the whole name.
  - By hand, such a chart is measured patch by patch with ChromIQ's chart-reading engine. Strip by strip, or with ArgyllCMS chartread, the readings could be filed under the wrong patches, so ChromIQ says so and does not start. If the engine stops on such a chart, ChromIQ keeps what was read and does not hand over to chartread.
  - A patch name longer than the engine can go to (15 characters, where a letter with an accent counts as two or more) is refused with an explanation before anything starts.
  - Charts with ordinary names are read exactly as before.
- **Measure tab, honeycomb charts on the i1iO table:**
  - The patches were drawn as the wrong hexagon over the printed ones, which looked like stars. They now match the print, for straight and zigzag strips.
  - The dot that marks a read row covered the row letter on every second row. All dots now stand in one column beyond the row letters, also for long letters such as AA to AH.
  - The frame around the current row was a zigzag across the next row. It now follows the row's own patches.
  - CR30 and SpectroScan charts were already right and are unchanged. Only the preview changed; chart files are byte-identical.

### Known issues

- The fix for patch names with a space has been tested with a simulated i1iO table and ChromIQ's chart-reading engine on its replay instrument, not yet on a real table. Please send the app log of your first run.
- The way back to X-Rite's own driver, as described in the Instrument drivers window, has not been tested: on a test computer the driver was removed as described, but whether an earlier X-Rite driver then comes back was not tried.
- ArgyllCMS scanin does not take a patch name with a space, so a scanner chart made with a strip or patch pattern that contains a space is not expected to scan. Use patterns without a space for scanner charts.
- The new texts are proposed and wait for approval, as usual.

## v4.3.93

**On Windows, ChromIQ can now give the i1iSis the USB driver it needs, from the Instrument drivers window, as part of the i1iSis Beta; START checks the driver before it sends anything; the i1iO table charts are much faster to edit and follow Knut's test of 4.3.91, with three of his charts as built-in presets; the paper edge in the preview is now off by default; several texts now say exactly what is known.**

### New

- **i1iSis (Beta) on Windows: the USB driver.** When the i1iSis charts Beta and its "measure with the i1iSis from ChromIQ" option are both on, the Instrument drivers window in Preferences lists a connected i1iSis in its own section, with its own button: "Install / Reinstall Driver for the i1iSis".
  - Nothing is installed until you press that button and answer "It is my i1iSis". The button installs the driver (libusb-win32, the one ArgyllCMS uses) for the i1iSis only; your other instruments keep the drivers they have.
  - Windows asks for permission with its security prompt; click Yes.
  - While the i1iSis has this driver, i1Profiler cannot use it. The window describes the way back to X-Rite's driver through Device Manager, as ArgyllCMS's installation guide describes it for instruments.
  - An X-Rite device that ChromIQ does not know (perhaps an i1iSis model it has not met yet) is listed as "possibly an i1iSis", with its numbers. Before anything is installed for it, ChromIQ asks you about each such device on its own, so one answer never covers another device. When more than one is connected, the question says how to tell them apart: unplug the others and open the window again. In Device Manager it then appears as "X-Rite device" followed by its numbers.
  - With the options off, the Instrument drivers window is exactly as before.
- **i1iSis (Beta) on Windows: START checks first.** Before ChromIQ sends anything to the i1iSis, START checks:
  - whether this Windows build of ChromIQ can drive a USB instrument on this computer at all (the x64 build on an ARM computer cannot) and says so first;
  - whether the i1iSis has the driver, and offers to open the Instrument drivers window when it does not;
  - whether the driver's file is in place, and offers to install it again when it is missing;
  - whether an X-Rite device ChromIQ does not know is connected without the driver. This is offered only when no usable i1iSis was found, so a working i1iSis is always tried first.
  The numbers of every device found go into the app log.

- **i1iO table (Beta): three built-in presets from Knut.** Honeycomb charts on A4 with 5.5 mm patches: 1850 patches with a clip border, 1872 patches without one, and 3700 patches on two pages. They are in the presets list only while the i1iO Beta is on.
- **SpectroScan: "Straight strips" for honeycomb charts.** Off by default. A chart with straight strips is read patch by patch, because ArgyllCMS's sheet reading for the SpectroScan expects the zigzag honeycomb; the Measure tab sets this for you and says why. Existing SpectroScan charts are read as before.

### Changed

- **i1iO table (Beta), after Knut's test of 4.3.91:**
  - Editing an i1iO chart is much faster: loading one of Knut's rectangular presets took up to 26 seconds and now takes 1.6 to 3.4 s, and one margin step takes about 0.2 s instead of over 2 s. The charts themselves are byte-identical.
  - With "Use instrument margins" off, an i1iO chart is judged like the charts of every other instrument: only against the margins you typed. The table's own rules still apply, such as the 12 mm it needs on the right for its run.
  - A margin box you typed into is never moved when you change the patch shape; the boxes you did not type into follow the new shape, so a new A4 honeycomb still holds 540 patches.
  - The built-in i1iO Instrument Limits use Knut's measured values (square patches: top 10 mm without a clip border, bottom 7.5 mm; honeycomb: left 8 mm). Values you changed yourself are kept, and saved charts keep their margins.
  - New i1iO charts start with an empty sheet text. A new chart of two or more pages prints a small "page 1/2" so the sheets can be told apart.
  - The margin warnings say where their number comes from (the row in Preferences > Instrument Limits), the right margin box says before Generate when it is below what the table needs, and the clip border warning names the Top value that clears it.
  - "Where the patches start" below a clip border is now shown as information, not as a warning.
  - Spacer and patch sizes take two decimals, as for the i1Pro.
  - Preset names say "Landscape" for the i1iO's landscape charts.
- **Faster builds:** the check for ink running over the page edge, which runs after every build, takes about a tenth of the time, with identical results.
- **Preferences > General: "Show the paper edge in the preview" is now off by default.** Tick it to show the thin grey line at the paper's edge in the chart previews. It is only shown on screen and is never part of a chart file or the printed sheet.
- **Truer texts:**
  - The i1iSis charts consent window and help now say what really happened: a tester has measured ChromIQ i1iSis charts on a real i1iSis XL with i1Profiler; other models and paper sizes have not been tried yet. The same correction is in the "Not yet" message, the Create Chart Instrument note and the strip letter help.
  - The consent window says that the option on its own sends nothing to the instrument; only the "measure with the i1iSis from ChromIQ" option does.
  - The README's i1iO introduction now describes what ChromIQ does with the table today.
  - The chart summary for an i1iO chart names the sheet as it is printed: "A4 landscape", or for example "A3, 2 pieces" when a larger sheet is cut into pieces.

### For contributors

- The GitHub test workflow (started by hand only) fetches the pinned wdi-simple from the v4.3.92 release, checks its SHA-256, and runs the Windows test that the i1iSis driver can be extracted. A mismatch or a download problem gives a warning and skips the check instead of failing the run.
- The Windows ARM64 test job installs again: PyMuPDF has no Windows ARM64 package, so it is left out there and the tests that need it skip with the reason.

### Known issues

- Installing the driver for the i1iSis has not yet been tried with a real i1iSis on Windows, and driving the i1iSis has still never run on a real device. Please send the app log of your first try.
- The new built-in i1iO limits are Knut's values; if your table needs more room, change them in Preferences > Instrument Limits and tell us.
- The new texts are proposed and wait for approval, as usual.

## v4.3.92

**ChromIQ can drive an X-Rite i1iSis itself, as a first try behind a Beta option that is off by default; i1iSis charts match i1Profiler more closely; the paper edge in the preview can be switched off; CR30 windows close cleanly.**

### New

- **i1iSis (Beta): measure with the i1iSis from ChromIQ (first try).** A new option under the i1iSis charts Beta in Preferences > Beta, off by default. With it on, START MEASUREMENT on an i1iSis chart drives the i1iSis over USB, without i1Profiler. With it off, START shows the i1Profiler steps exactly as before.
  - A window opens only when you have to do something: to lay the sheet in, for a model ChromIQ has not seen, or when something went wrong. Return and Enter press the green answer, as in the i1iO table's windows.
  - When you press START, the i1iSis starts up first: for a few seconds its head moves and its rollers turn backward to clear any sheet left inside. Lay the sheet in only when ChromIQ asks.
  - While a sheet is read, the chart preview outlines the row being measured, marks the rows already read, and follows the page.
  - A chart of several pages is read sheet after sheet. Finished pages are kept: if you stop or cancel on a later page, the next START offers to read only the missing pages. The measurement is saved when every patch is read, and it is filed like any other measurement (verification, calibration and averaging included).
  - Stop ends as soon as the step under way is finished, and the sheet is fed back out. After a fault ChromIQ switches the lamp and motors off and feeds the sheet out where it can, and the window says what really happened. To stop at once, switch the i1iSis off at its power switch.
  - Another i1iSis model or firmware is never refused: it is tried with the closest settings, and the app log says so. ChromIQ sends only the kinds of command seen in recordings of the i1iSis, never writes anything into it, and keeps the reading head over the width of the widest sheet the model takes.
  - The app log keeps every command and answer (never the serial number), so a log is all we need when something looks wrong.
- **Preferences > General: "Show the paper edge in the preview".** On by default. Untick it to hide the thin grey line at the paper's edge in the chart previews. It is only shown on screen and is never part of a chart file or the printed sheet.

### Changed

- **i1iSis charts (Beta):** an A4 chart's i1Profiler test chart (.txf) now names the real A4 page when i1Profiler finds the same grid on it. Other papers keep a custom page size, and Start now explains why i1Profiler shows it.
- **i1iSis charts (Beta):** the printed column names follow i1Profiler past 26 columns: A to Z, then 2A, 2B and so on, instead of AA, AB. The patch names in the chart files and in i1Profiler's test chart are unchanged, so measurements pair as before. A chart generated again from an older save prints the new letters.

### Fixed

- **i1iO table (Beta):** on a honeycomb with "Prioritise chart area", "Auto" filled only part of the sheet and the message after Generate gave a wrong page capacity. Both now count the honeycomb the build really makes (2000 patches on an A4 sheet at 5.6 mm with 4 mm margins).
- **CR30:** its background workers are now tidied up on the main thread, which avoids a rare hang of the kind found while testing 4.3.91 and a slow leak. Closing the CR30 learn window no longer crashes.

### Known issues

- Driving the i1iSis is built from two USB recordings of one i1iSis XL and has never run on a real device. Start with an A4 chart, and please send the app log of your first try.
- How far the head travels on the widest sheets (A3+ and 13 x 19 in) is worked out from the model's sheet size, not recorded.
- On Windows ChromIQ cannot install the USB driver the i1iSis needs yet.
- The new texts are proposed and wait for approval, as usual.

## v4.3.91

**The i1iO table chart from Knut's check of 4.3.90: the clip border can run along the bottom and be narrower, its text can be aligned, honeycombs follow the chart area settings, margins can go down to what the table really needs, and the Tab key follows the screen everywhere.**

### New

- **Clip border text Alignment:** a new "Alignment" choice under Font and Size places your own text in the clip border: Centre beside the logo (the placement so far), against the Left or Right margin (Top or Bottom on a band down the side), Centre of available space, or Centre between the margins. Once you change the clip border's content, the text's capitals line up with the middle of the logo's letters.
- **i1iO table (Beta):** Preferences, Printing has "Printer's unprinted edge for i1iO charts" (5 mm). A corner bracket closer to the paper edge than this is a warning that names the margin box to make larger and by how much. It is a separate setting from the edge of each printer, because a chart is laid out before a printer is chosen.
- **i1iO table (Beta):** Preferences, Instrument Limits has a second i1iO row for hexagonal patches (16 / 6 / 6 / 12 mm), used for honeycomb charts. The Instrument Limits fields now read Top, Right, Bottom, Left, as in Create Chart.
- **The Tab key** moves from field to field in the order they are shown on screen, on every main tab, in the Manual panels and on every Preferences page.

### Changed

- **i1iO table (Beta), new charts:**
  - The line at the bottom of the sheet is the standard Sheet text, filled in with `{logo} {project} {page}` for a new chart. "Stamp layout summary" can be printed after it.
  - `{page}` prints "page 1/2", as on every other chart.
  - The clip border can run along the bottom of the sheet, and can be as narrow as 10 mm.
  - The patch numbers stand next to the patches.
  - "Logo move" X moves right and Y moves down, as the sheet lies on the table.
- **i1iO table (Beta):** on a honeycomb, "Prioritise chart area" follows the calculation method. "By patch width" treats the width as a minimum. "By columns / rows" gives the largest hexagon that holds at least the strips and patches asked for.
- **i1iO table (Beta):** every margin, the Instrument Limits rows and the text distances can go down to 4 mm and below. A honeycomb with 4 mm on every edge builds and tells you which brackets come close to the paper edge. A chart read in strips keeps the blank paper the arm needs before and after each strip.
- **i1iO table (Beta):** "Patch shape" (Rectangular or Hexagonal) and "Straight strips" sit where the CR30 has its shape choice, in both layout choices. Mode and Patch scale are no longer shown for the i1iO and the FD-9, which offer only one choice.
- **"Content move" is now "Logo move".** It moves the logo or the imported image. Your own text keeps its place, except with "Centre beside the logo". Once you have changed the clip border's content in this version, a move across the clip border also takes the text with it. A chart saved earlier keeps its text where it was.
- **Clip border narrower than 20 mm:** on new i1iO charts the logo shrinks smoothly with the room it has. When the text distance leaves little or no room in the band, the warnings field says so and names the clip width and T or B.
- **Run Description help:** item 5 is the print quality set in the printer driver, and a new item 7 is the quality setting used when building the profile.
- **Measured from Preview:** an edge within one printed pixel of the margin you typed shows the typed number. The Left minimum on an i1iO chart explains in its tooltip why it can differ from Preferences.
- **Translations:** every new and changed text is in all 13 languages.
- **i1iO charts made with earlier versions** build as they were built. "Use the current layout" now also brings a 4.3.89 or 4.3.90 chart to today's rules, and nothing on disk changes until you press Generate Chart.

### Fixed

- **New run:** after a run changed instrument, "New run" then Generate Chart made a chart for the old instrument. A new run now starts from the active run's settings.
- **i1iO table (Beta):** with the clip border at the bottom, the warnings spoke about Top with impossible numbers and the patch numbers stayed at the top. The warnings now name the side the band is on, and the numbers stand next to the patches.
- **i1iO table (Beta):** "By columns / rows" on a honeycomb always gave the smallest hexagon. It now gives the largest one that fits.
- **i1iO table (Beta):** a chart with a corner bracket off the sheet is refused with the margin box to make larger and by how much. A square-patch chart also says why it needs more paper at Left and Right than a honeycomb.
- **i1iO table (Beta):** a Sheet text left off for lack of room is said in the warnings field, as on the other instruments.
- **i1iO table (Beta):** "The strip letters are printed over the patches" was shown on a honeycomb with room to spare. Letters past "Sides" are now said.
- **i1iO table (Beta):** no more red warnings for text 0.1 mm past its text distance, which came from placing text in whole printed pixels.
- **i1iO table (Beta):** "Use the current layout" no longer leaves an empty Sheet text, and a clip border chosen at the Bottom stays at the Bottom.
- **Clip border:** the Alignment list now matches the band after you switch instrument.
- **Every dropdown list:** greyed entries look greyed, including the report-type headings in Preferences.

### For contributors

- The guide for adding an instrument has a new Step 4a: one implementation per instrument family with a profile per model, a model without its own profile is driven with the closest one and never refused, and a driven instrument uses the normal START with pop-ups only where the user must act.

### Known issues

- The new and changed texts are proposed and wait for approval, as usual.
- Margins of 4 mm have not been tried on a real i1iO table yet.
- A hexagon has one size, so on a honeycomb "By columns / rows" is exact in one direction only. The other direction gets as many patches as fit.
- Nothing sent to the table changed. These are chart layout, warning and display changes.

## v4.3.90

**"Use instrument margins" now works the same for every instrument: the margin boxes are what the chart is built from, and a saved chart keeps its margins. Fixes for the i1iSis and Barbieri chart Betas from a check against the lessons of 4.3.89.**

### Changed

- **Use instrument margins, every instrument:** the four margin boxes are what the chart is built from. A chart you open keeps the margins it was saved with. The boxes copy your Preferences > Instrument Limits row when you tick the box, choose another instrument or paper, change the row in Preferences, or start something new (the Chart Layout preset, Reset, your saved defaults). The greyed boxes say whether they show your row or numbers saved with the chart. Until now a ticked chart was laid out on today's row when it was opened, whatever its boxes showed; the i1iO has worked the new way since 4.3.89. A ticked chart saved before its row was changed now builds with its saved margins.
- **Preferences > Instrument Limits:** a row you have not set shows the built-in values that "Use instrument margins" uses (it showed 0 / 0 / 0 / 0). Nothing is stored until you change a number. A changed row reaches ticked margin boxes as soon as Preferences closes.
- **i1iSis chart (Beta):** T, B and the sheet text's font, size, bold, italic and alignment are greyed with the reason (the i1iSis prints its own texts in its name line).
- **Barbieri Spectro 100xy chart (Beta):** "Mode" (one entry) is greyed with its reason, and "Check patches at the corners" is greyed on a calibration run.
- **Default charts of every instrument are unchanged.**

### Fixed

- **Barbieri Spectro 100xy chart (Beta):** strip letters switched on with Size "auto" printed 0.34 mm tall. They now start from 3 mm, fit the column and the space above the first row, and Line distance is measured from the letters' ink (1.0 mm printed as 0.43 mm). When they cannot fit, the chart says so. Strip letters stay off by default.
- **i1iSis chart (Beta):** Line distance under the strip letters is measured from their ink (it was up to 0.21 mm more).
- **Barbieri Spectro 100xy chart (Beta):** when Gateway's limit of 99 patches across or down leaves part of the page empty, the Right or Bottom margin box is outlined in red and says by how much.
- **Labels:** the first change to the label style (for example Bold) shows in the auto-update preview at once. A greyed Bold or Italic says why.

### Known issues

- The new texts are proposed and wait for approval, as usual.
- The "Use instrument margins" change replaces an earlier agreed behaviour (#93); the specification marks it as awaiting confirmation.

## v4.3.89

**The i1iO table chart layout, corrected from Knut's check of 4.3.88: strip letters keep the line distance, margins are the numbers in their boxes, greyed choices look greyed, and old i1iO charts can take the current layout.**

### New

- **i1iO table (Beta):** an i1iO chart made with an earlier ChromIQ shows a line in Create Chart with a "Use the current layout" button. Only the button moves the chart to today's layout rules, and nothing on disk changes until you press Generate Chart. Opening such a chart never converts it.

### Changed

- **i1iO table (Beta):** "Use instrument margins" now copies the Instrument Limits row from Preferences into the margin boxes exactly, as for the other instruments; unticked, the margins are free. The numbers in the boxes are what the layout uses. When the clip border and its corner brackets need more room at the top than the Top margin, the Top box is outlined in red and Measured from Preview says where the patches really start.
- **i1iO table (Beta):** the strip letters stand in a column as wide as the widest label, and the underline keeps exactly the Line distance from the letters' visible ink for Left, Centred and Right. The strip-indicator gap moves the letters and the line, never the patches, as on the other instruments. The Left minimum shown under Measured from Preview is what puts the letters at the Sides distance.
- **i1iO table (Beta):** T, B and Sides share one range, as on every chart (0 means not used, 4.0 mm). An older chart reaches "Prioritise chart area", the Top/Bottom markers and the free margins through "Use the current layout".
- **i1iO table (Beta):** the clip border's content runs from Sides to Sides across the full width.
- **"Centered" is now "Centred"**, the spelling the rest of the app uses. Line thickness and Line distance show their unit.
- **Create Chart:** the Layout frame's fields and checkboxes line up.
- **i1iO charts made with 4.3.86 to 4.3.88**, when generated again, keep their margins and patch positions; their strip letters (with an underline) and clip content are drawn at the new places.

### Fixed

- **i1iO table (Beta):** the preview of the clip border's content is a shrunk view of the band again (it was drawn about forty times too large).
- **Every dropdown list:** greyed entries look greyed in every theme. On the i1iO, Side and Strip label position say why only one choice is possible.
- **i1iO table (Beta):** honeycomb charts offered Top/bottom printer helper markers and printed nothing; that choice is now greyed with the reason (neighbouring strips are half a patch apart), and the side markers print.
- **Preview:** a hairline marks the real paper edge when the sheet is framed, so the pointer readings at the edge are easy to match.
- **Profile run list:** every run gets the same spacing when any run has a description.

### Known issues

- The new texts are proposed and wait for approval, as usual.
- Nothing sent to the table changed; these are chart layout and display changes.

## v4.3.88

**Help cards checked against the current app, with each instrument's own steps added to the existing cards, and clearer i1iO table logs (from a second table owner's test).**

### Changed

- **The help cards were checked against the current app.** Five statements that were no longer true are corrected (for example, there is no green status light to wait for, Change Order exists, and IMPORT works for every run type except Calibration).
- **The cards now include each instrument's own steps** where the workflow differs, in the existing cards rather than new ones: the i1Pro 2 dual scan, the i1iO table, the i1iSis, the Barbieri and the FD-9. Notes about a Beta show only while that Beta is switched on.
- **"Where are my files"** lists the extra files each Beta writes, while that Beta is on.
- **i1iO table (Beta):** the minimum shown under "Measured from Preview" and its warnings now use the number in the margin box.

### Fixed

- **i1iO table (Beta):** the "reading options" log line now says when rows are read patch by patch, the aiming line says square or hexagonal patches as the chart has them, and the app log says how the rows are read.
- **i1iO table (Beta):** strip readings now carry the same calibration-standard line (`DEVCALSTD "XRGA"`) as patch-by-patch readings. A measurement that mixes readings in different standards carries none.

### Known issues

- The new help-card texts are proposed and wait for approval, as usual.
- The table changes are log lines and file headers only; nothing sent to the table changed.

## v4.3.87

**i1iO table (Beta): fixes found by testing 4.3.86 on screen. Margins stay as you typed them, and the text distances, the chart offset and the warnings do what they say.**

### Fixed

- **Margins on new i1iO charts stay as you typed them.** Changing B, the label size, or going from a hexagonal to a square chart no longer rewrites the margin boxes by itself.
- **A small Top or Bottom margin is now laid out as typed, with a warning,** instead of being raised quietly. The patch numbers sit 1 mm above the patches.
- **With the clip border on, the patch numbers keep clear of the clip text on a fresh chart.** The "too close" warning now measures the printed text, so it fires only when the two really are too close, and following its advice clears it.
- **The chart offset moves the chart by the amount you type,** down to what the table needs at the edges.
- **The advice is correct now when a corner bracket would fall in the printer's edge.**
- **The Notes box says "landscape" on landscape charts.**

### Known issues

- The changed texts are proposed: they are shown in the app and wait for approval, as usual.
- These fixes have been tested on the simulated table only, not yet on a real table.

## v4.3.86

**i1iO table (Beta): i1iO charts are now ordinary landscape charts on ChromIQ's standard layout, and the standard controls work on them as the preview shows the chart (Knut).**

### New

- **i1iO charts are now laid out like every other chart (Knut).** An i1iO chart is an ordinary landscape chart, as it lies on the table and as the preview shows it. A new option, **"Strip label position"**, says where the strip letters go: **Left** for the i1iO, **Top** for every other instrument (unchanged). The standard controls now work on i1iO charts exactly as the preview shows the chart:
  - the margins;
  - the text distances T, B and Sides: the clip border text starts at T, and the strip letters stand at Sides;
  - the label offset and the chart offset;
  - the letter alignment ("Left" lines the letters up at Sides);
  - the clip border on top, with its area and a preview of its content;
  - the helper markers;
  - the pointer, which counts from the top left;
  - "Measured from Preview", which names the edges as you see them;
  - all the warnings about text positions and overlaps.

  A default chart looks the same as before and is shown the same way in the preview. Charts you made before keep building exactly as they were.
- **"Prioritise chart area, then fit patches" now works for i1iO charts.**

### Changed

- **"Clip" is now called "Sides", for every instrument (Knut).** It is the text distance from the left and right page edges.
- **Margins on new i1iO charts have no fixed minimum any more.** Below ChromIQ's own values you get a warning instead. Generate still refuses only what would harm a measurement or the table: a run within 2 mm of the paper edge, or a corner mark in the printer's edge. Preferences > Instrument Limits now has a row for the i1iO, and "Use instrument margins" works for it.
- **New hexagonal i1iO charts leave out the blank runs at both ends,** which only strips need. An A4 chart now holds 540 patches instead of 500, a Letter chart 525 instead of 504. Hexagonal charts you made before keep their patches.
- **The patch numbers keep at least 1 mm away from the clip border text and from the patches (Knut).**
- **The line with the chart's name is now the standard sheet text at the bottom (B).** On new i1iO charts it is left off when it would touch the patches, and a notice says so and how to bring it back.

### Fixed

- **The clip border's area and its content preview now show for i1iO charts.**

### Known issues

- The changed texts are proposed: they are shown in the app and wait for approval, as usual.
- The new layout has been tested on the simulated table only, not yet on a real table.

## v4.3.85

**ChromIQ is now under the AGPLv3, and it says plainly which of its parts come from ArgyllCMS (issue 218, raised by Graeme Gill, the author of ArgyllCMS).**

### Changed

- **Licence: ChromIQ is now under the GNU Affero General Public License v3 (AGPLv3).** Until 4.3.84 ChromIQ was under the GPLv3. The AGPLv3 is the licence of ArgyllCMS, which ChromIQ is built on. Code that others contributed keeps its own licence (for example the FD-9 driver, GPL-3.0-or-later) and is combined with the rest as section 13 of both licences allows. The `LICENSE` file, the README, the website, the build files and Preferences > Licences show the new licence. ChromIQ's complete source is the public GitHub repository.
- **Attribution: the profile engine and other parts of ChromIQ are derived from ArgyllCMS, by Graeme W. Gill.** The profile engine was written with AI tools that were trained on, and compared against, ArgyllCMS, and it is likely to contain material copied from ArgyllCMS. The statement in the profile engine's code that it was "clean-room" and that "no Argyll code was copied" was wrong and has been removed; so has the README's sentence that ArgyllCMS is only used "at arm's length". A new `NOTICE` file lists every part of ChromIQ that contains or is derived from ArgyllCMS (the profile engine with its gamut mapping port and CIECAM02, the shipped and patched ArgyllCMS sources, the measuring and gamut-mapping helpers, parts of the chart layout engine, the colorimetry tables), with Graeme W. Gill's copyright, and each of those files now says so at the top. The `NOTICE` file also comes with the app and can be found under Preferences > Licences. Thank you to Graeme Gill for raising this (issue 218).

## v4.3.84

**i1iO table (Beta): a table that describes itself differently is no longer stopped, and the "Calibration Complete" window gives the right steps for the i1Pro 2 dual scan, the SpectroScan and the ColorMunki.**

### Changed

- **i1iO table (Beta): a table that describes itself differently is no longer stopped (issue 129).** Right after the firmware, ChromIQ asks the table a second question about itself. A second i1iO 2 answered it differently from the table we recorded, and ChromIQ stopped there. Nothing ChromIQ sends depends on that answer, so it is now only written into the log, and the table goes on. Only an answer that cannot be read still stops the table, before anything moves. The firmware and this answer are now written into the log in plain words as soon as they are read, also when the start stops.
- **The "Calibration Complete" window now gives the right steps for the i1Pro 2 dual scan (Knut).** It explains the ruler, the two passes per strip (pass 1 with the lamp, pass 2 with the UV light, without lifting the instrument) and what to do when pass 1 did not read. A line also says which keys work between the two passes. Patch by patch, it says that each press reads the patch twice.
- **SpectroScan, patch by patch.** The steps no longer contradict each other. You bring the measuring head over the highlighted patch and press Return; the table lowers the head, reads and lifts it again.
- **ColorMunki.** The note about the beep now says that the ColorMunki first takes a short reading in the dark, instead of naming the lamp of the i1Pro.

### Known issues

- The changed texts are proposed: they are shown in the app and wait for approval, as usual.

## v4.3.83

**Change Order opens from the run list, better Run Description examples, and a calmer short-patch warning for the i1Pro.**

### New

- **Change Order now opens from the run list (Knut).** The "Change Order" button from 4.3.82 is gone from the bar. Instead, the open "Profile run" list ends with the line "To change the order of listed profile runs, click here.", like the note under the preset list on Create Chart, in the colour of the tab you are on. The line is hidden where changing the order is not possible: with one run, in Calibration, and while measuring or building.
- **Better examples for the Run Description (Knut).** The (i) help now suggests one way to name runs so they are easy to tell apart, for example Brilliant_Supreme_Matte_230gsm_Media-EM_HighQ_M0_1944p_2026.10.21 (paper, type, weight, printer media setting, quality, measure mode, number of patches, date). Any text still works.

### Changed

- **Short patches on the i1Pro (Knut).** The red warning about short patches now appears for the i1Pro, i1Pro 2 and i1Pro 3 only below 7.0 mm along the strip, which is X-Rite's own minimum in i1Profiler. From 7 to 10 mm there is only a calm note in the log about reading each strip at a steady pace. Before, 50 of the 80 built-in i1Pro presets showed the warning; now none does. The ColorMunki and the i1Pro 3 Plus keep their limits.

### Fixed

- **Option lists on the Measure tab could be used while their box was off (Knut).** "Spectral filter type (-F)", "XRGA instrument correction (-A)" and "Patch consistency tolerance (-T)" were sometimes active with their checkbox off when the tab was opened. They now always follow their checkbox.

### Known issues

- The changed texts are proposed: they are shown in the app and wait for approval, as usual.

## v4.3.82

**Change Order for the runs of a project, and every firmware of the i1iO 2 table is accepted (Beta).**

### New

- **A new "Change Order" button (Knut's request).** It sits on the bar between Duplicate and Delete and opens a "Change Order" window. There you move runs up and down to choose the order in which they are listed under "Profile run". Only the place in the list changes: run numbers, folders and everything in them stay as they are. Once a project has its own order, the list shows the place and the real run number, for example "#2 (run 3, overwrite)", with each run's description below. Every run list in ChromIQ follows the same order. If an older ChromIQ changes the runs so that the order no longer fits, the list goes back to number order and tells you so once.

### Changed

- **i1iO table (Beta): every firmware of the i1iO 2 is accepted (issue 129).** A table with firmware 1.08 was refused because our recording was made on 1.07. ChromIQ now accepts any firmware of the i1iO 2 table and writes the firmware version into the log at START. The commands sent to the table are unchanged. Only a device that does not answer like an i1iO 2 table is still stopped, after one line and with nothing moved.
- **The table's step question now says why it is asked:** only after a Stop, a problem report or a fault. The next measurement runs without these questions again.

### Known issues

- The changed texts (the Change Order window and the table's step question) are proposed: they are shown in the app and wait for approval, as usual.
- The firmware change has been tested on the simulated table only, not yet on a real table with firmware 1.08.

## v4.3.81

**i1iO table (Beta): the corner brackets on square charts take the same shape as on hexagonal charts.**

### Changed

- **Square charts for the i1iO table (Beta) now get corner brackets of the same shape as the hexagonal charts.** Both short lines of each bracket point back towards the patches, and the corner where they meet sits just outside the patches. You still aim at that corner: push the arm until the cross hairs of its sight sit on the corner of each bracket, as before. In 4.3.80 the brackets of square charts were turned the other way round by mistake; they now match the hexagonal charts, and no line comes near a strip. Charts you printed with 4.3.80 can still be used: the table aims at the corners those charts recorded, so you do not need to print them again. The patches are unchanged: the same number, in the same places and in the same order.

### Known issues

- The changed help text about the corner brackets is proposed: it is shown in the app and waits for approval, as usual.
- The new bracket shape has been tested on the simulated table only, not yet on a real table.

## v4.3.80

**i1iO table (Beta): corner brackets to aim at on square charts, and no more step-by-step option.**

### New

- **Square charts for the i1iO table (Beta) now have thin corner brackets to aim at.** They follow the table owner's feedback: with thinner lines and no square around them, they are easier to see and to aim at than the crosses. A square chart now gets a thin bracket, two short lines at a right angle, just outside three of the corners of its patches. You push the arm until the cross hairs of its sight sit on the corner of each bracket: top left, bottom left, bottom right. You find the choice under "Aiming marks" on Create Chart: "Corner brackets" is the default, and "No aiming marks" is the other choice, where you aim at three corner patches instead, as X-Rite's own software does. Either way, the patches are the same as before: the same number, in the same places and in the same order. Charts of hexagonal patches always have their brackets.
- **The "Guided, step by step measurement" option is removed from the i1iO table (Beta).** Every table measurement now runs without asking you before each step, from the very first one on a new table. If something goes wrong, or you press Stop, ChromIQ still asks you before every further step for the rest of that sitting, as before. The questions that are always asked (for example when the table was just switched on, or when you need to lay the next sheet) stay. If you had switched the option on, that stored choice is no longer used. The consent page gains one sentence about the arm's moves; you are not asked to confirm it again.

### Changed

- **A chart printed with aiming crosses must be made again for the i1iO table.** Because the table now aims at corner brackets, ChromIQ does not start the table with a chart that an earlier ChromIQ made with aiming crosses. It tells you so and asks you to make the chart again (Create Chart, Generate) and print it. This is a change in a Beta feature; nothing changes for any other instrument.

### Known issues

- The new and changed texts (the aiming marks, the message about charts with crosses, the consent sentence) are proposed: they are shown in the app and wait for approval, as usual.
- The corner brackets and the measurement without the step-by-step option have been tested on the simulated table only, not yet on a real table.

## v4.3.79

**i1iO table (Beta): "Guided, step by step measurement" is now off by default, and the first measurement on a new table is still guided.**

### New

- **On the i1iO table (Beta), "Guided, step by step measurement" is now off by default.** The table owner's real measurements without it went cleanly from start to finish, so ChromIQ no longer asks you before each step unless you want it to. If you had switched it on yourself, it stays on: your stored choice is kept. You can change it at any time in Preferences > Beta.
- **The first measurement on a new table is still guided.** If ChromIQ has no record of a completed measurement on a table, its first measurement there is always guided step by step, and a notice tells you why. Later measurements follow your setting. A table that ChromIQ cannot identify always stays guided.
- **The consent page is shown once more.** Its wording now explains the new default, so ChromIQ asks you to read and confirm it one more time before the next table measurement.

### Fixed

- **A line in the session log no longer says that a row is read again at 61 mm/s when the automatic patch-by-patch reading takes it.** The line is now written only when the row really is read again at ChromIQ's own speed, after you choose to read it again.

### Known issues

- The new texts for the first guided measurement and the consent page are proposed: they are shown in the app and wait for approval, as usual.
- The rule that the first measurement on a new table is guided has been tested on the simulated table only, not yet on a real table.

## v4.3.78

**Long texts on Create Chart are shown from their beginning, the Profile run list shows each run's description, and Delete run is safer.**

### New

- **The three text fields on Create Chart show their text from the beginning.** The printer profile project name, Run Description and Run Chart Notes fields now show a text that ChromIQ puts in from its first word, instead of its end. When the text is too long for the field, its tooltip shows the full text. Typing in the fields works as before.
- **The Profile run list shows each run's description.** When you open the Profile run list, each run's description is shown under its name, in smaller grey text, so you can tell your runs apart at a glance.

### Fixed

- **Delete run is no longer possible while ChromIQ is building a chart or profile or running a tool.** The button is greyed, its tooltip says why, and it comes back when the work is done.
- **A rare problem where an interrupted renumbering could leave run folders in the wrong place.** When deleting a run renumbers the runs after it and a step of that fails, ChromIQ now puts every folder back where it was. Before anything moves, it also checks that no other folder is in the way, and if one is, it deletes nothing and tells you.
- **If an earlier deletion did not finish, ChromIQ now says so and changes nothing.** This can happen if the app or the computer stopped in the middle of a delete. ChromIQ notes it in the log, greys Delete run in that project with the reason, and leaves every file as it is.

### Known issues

- The new texts for Delete run are proposed: they are shown in the app and wait for approval, as usual.

## v4.3.77

**i1iO table (Beta): a row that cannot be read as a strip is now read patch by patch automatically, by default.**

### New

- **Automatic patch-by-patch reading is now on by default on the i1iO table (Beta).** When a row cannot be read as a strip, ChromIQ reads that row patch by patch by itself, once, and then goes back to strips for the next row. This is now on by default, because it worked on a real table: in the first test, all three refused rows were read patch by patch automatically. If you switched the option off before, it stays off.
- **No more question about the rest of the page while it is on.** With the option on, ChromIQ no longer asks whether to read the rest of a page patch by patch: each refused row is simply tried patch by patch on its own. If a row cannot be read patch by patch either, ChromIQ asks you, as before.
- You can switch it off in Preferences > Beta, under "X-Rite i1iO support (beta)". With it off, everything works as in 4.3.76, the question about the rest of the page included.

### Fixed

- **The log line for hexagonal charts.** On a chart with hexagonal patches, the log now says that ChromIQ aims at the corners of the printed brackets, instead of naming the "Aim at" choice, which does not apply to these charts.

### Known issues

- Not yet seen on a real table: a dual-scan row read patch by patch automatically, a row refused for a reason other than its placement, an automatic try that fails as well, and Stop, End or a problem report during an automatic try. These were tested with the simulated table only.
- The reworded help text for this option in Preferences is proposed: it is shown in the app and waits for approval, as usual.

## v4.3.76

**Verification runs now start in the measurement mode your profile's readings were taken in, and every profile records its measurement mode.**

### New

- **Verification runs start in the profile's measurement mode.** When you verify a profile, the Measure tab now starts on the mode the profile's readings were taken in: M0, M1 or M2, and for the i1Pro 2, dual scan. You can still change it. If you choose a different mode, ChromIQ shows a short warning, and when you press START with a mode that does not match, it asks you once whether you want to go on. A line in the Measure tab tells you which mode the profile's readings were taken in.
- **Every profile now records its measurement mode.** Each profile build notes the mode its readings were taken in, so a later verification can start in the same one.
- Profiling and calibration runs and the reports are unchanged.

### Known issues

- The new texts are proposed: they are shown in the app and wait for approval, as usual.

## v4.3.75

**i1iO table (Beta): on hexagonal charts the row letters go down in one straight line, and the frame around the row being read follows the hexagons' outline.**

### New

- **i1iO table (Beta), hexagonal charts: the row letters go down in one straight line.** Before, they followed the zigzag of the honeycomb's edge. Now they line up, which makes them easier to read. No patch moves: only the letters' place on the printed sheet changes.
- **i1iO table (Beta), hexagonal charts: in the Measure tab, the frame around the row being read follows the outline of its hexagons**, both with the honeycomb turned to straight strips and without, instead of a plain rectangle around them.
- Square i1iO charts are made and shown exactly as in 4.3.74.

### Fixed

- A harmless error message that ChromIQ's own test tools could print when they shut down is gone. You never saw it in the app.

### Known issues

- These changes are tested on the simulated table only; they have not run on a real i1iO table yet.

## v4.3.74

**i1iO table (Beta): a new option, off by default, reads a row patch by patch by itself when its strip could not be used. Charts for the table can now have hexagonal patches, which fit more patches on a sheet.**

### New

- **i1iO table (Beta): "If a row cannot be read as a strip, read it patch by patch automatically".** A new option in Preferences > Beta, under the i1iO table option, and off by default. When it is on and the arm has driven to the end of a row but the strip's readings could not be used, ChromIQ reads that row patch by patch by itself and goes on, instead of asking you. It is the same as answering "Read it patch by patch" yourself, only without the question, and it is slower (a few seconds for each patch). The panel and the log say which row was read this way, and why.
- It tries this only once for each row: if the row read patch by patch cannot be used either, ChromIQ asks you as before.
- ChromIQ still always asks you when the reason points at a hand, the sheet, the table or the instrument: when the colours say the sheet may have moved, when anything went wrong before or during the move, and after you pressed Stop or reported a problem.
- With the option off, everything works exactly as in 4.3.73.
- **i1iO table (Beta): hexagonal patches.** Create Chart > Manual has a new "Patch shape" choice for i1iO charts: "Square" (the default, as before) or "Hexagonal (patch by patch only)". Hexagons fit together like a honeycomb, so a sheet holds about 10 to 14 % more patches than squares of the same width.
- The honeycomb is turned 30° by default, so every strip runs in a straight line and the arm moves straight from patch to patch. You can switch this off with "Straight strips (turn the honeycomb 30°)".
- Hexagons touch each other, so there are no spacers. A thin bracket is printed just outside three corners of the patches, and you aim at the corner of each bracket.
- A chart of hexagons is read patch by patch only, never as strips. The Measure tab keeps "Patch-by-patch mode" ticked for it, and the preview shows the hexagonal patch being read.
- With Patch shape left on Square, charts are made exactly as in 4.3.73.

### Known issues

- The new option and the hexagonal charts are tested on the simulated table only; neither has run on a real i1iO table yet. The table owner is kindly asked to try it and tell us how it goes.
- The new texts of this version are shown as proposed texts and may still be reworded.

## v4.3.73

**i1iO table (Beta): a row read on the instrument's factory wavelength scale is refused before anything moves. The Print tab's buttons no longer touch in German and other long languages.**

### Fixed

- **Print tab: the four buttons no longer touch** in German, Italian, Dutch and Ukrainian. The row stays one row: the buttons' side padding comes down first, and only if that is not enough the labels wrap inside their buttons. No word is cut, and English stays as it was.
- **i1iO table (Beta): the page check counts only the rows it really compared.** Rows whose neighbours are too similar to tell apart, and a short first row, are no longer counted as checked.
- **i1iO table (Beta): a row that would be read on the instrument's factory wavelength scale is refused before anything moves**, and a calibration at home follows before the row is read.
- **i1iO table (Beta), dual scan: the kept dual calibration remembers its wavelength offset** and is reused only while the offset stays within 0.2 nm.
- **i1Pro 2 dual scan (Beta): a clearer message when pass 1 was not read** ("the instrument is waiting: press its button once"), and no stray "pass 1" line after All Strips Read.

### Documentation

- Why ChromIQ's i1iO table readings and i1Profiler's can differ slightly: a help text behind the (i).

### Known issues

- All of these fixes are tested on the simulated table and a simulated USB connection only; none has run on a real instrument yet.
- The new texts of this version are shown as proposed texts and may still be reworded.

## v4.3.72

**i1Pro 2 dual scan: stopping or ending a measurement while ChromIQ waits for the button press no longer leaves the instrument stuck. Only these strips: START and the ending name the same strips.**

### Fixed

- **i1Pro 2 dual scan (Beta): stopping or ending the measurement while ChromIQ waits for the one button press after a first pass no longer leaves the instrument stuck** (before, it needed unplugging). Stop, Save and stop, Discard and stop and End measurement now wait for that one press, which finishes the strip, and then do what you asked; a second Discard and stop still ends the reader at once. The status line asks for the press.
- **i1Pro 2 dual scan (Beta): if no press comes within 60 seconds, the measurement ends**, and a window asks you to unplug the i1Pro 2 and plug it in again before you measure again.
- **i1Pro 2 dual scan (Beta): quitting ChromIQ during that wait waits for the press** (up to 60 seconds more) instead of cutting the instrument off. If the unplug-and-replug window then appears, it closes by itself after 30 seconds, so a logout or shutdown is not held up; its text stays in the log.
- **i1Pro 2 dual scan (Beta): the "Hardware Failure" prompt of a strip can be ended.** Its Give Up now ends the reader, and the Instrument Error window's Give Up says what it does.
- **i1iO table (Beta), Only these strips: the end now names the same strips read without the page check as START does.**
- **i1iO table (Beta), Only these strips: a strip with no neighbour is read again after new aims** when a step is ended after a failed row, as the design says.

### Documentation

- Confirmed by Sebastian (Basti) on 2026-11-29: the i1Pro 2 dual scan's wait for the press when you stop (section 21 of the dual scan design, Note 14 of the exit strategy).

### Known issues

- The i1Pro 2 fix is tested on a simulated USB connection only; it has not run on a real instrument yet.
- The page check counts rows whose neighbours differ by less than 12 dE76 as judged although they are skipped; unchanged in this version.
- The new texts of this version are shown as proposed texts and may still be reworded.

## v4.3.71

**i1iO table (Beta): on a chart without aiming crosses you can aim at the outer corners of the corner patches instead of their centres.**

### New

- **i1iO table (Beta): "Aim at (charts without crosses): Patch centres / Outer patch corners"** in the Measure tab, beside "Only these strips", in Guided and Manual, for a table chart. With Outer patch corners you put the cross hairs on the outer corner of each of the three corner patches, where its two outer edges meet, with one hair along each edge, instead of guessing the middle of a plain patch. The aiming pages name the corner and its patch ("Aim at the top-left corner of patch A1") and the preview rings that point. Aims that fit the other way are refused, and the refusal says so; ChromIQ never switches by itself. Patch centres stays the default. The choice is stored with the target and kept by Save as Defaults; for a chart with crosses on every page it is greyed, and pages with crosses are always aimed at their crosses. The explanation is behind the (i).

### Changed

- **i1iO table (Beta): only the three aimed points change.** Every patch and every row is read where it is read with the centres, and nothing new is sent to the table. The one line that follows an aim directly, the first careful step towards the front of the table, starts half a patch further out along the row, at the corner the arm was pushed to by hand. A sheet laid at the very left edge is refused a few millimetres earlier, with the usual advice.
- **The logs say which way was used:** the app log at START and with every page's aims, the session log for every aim.

### Documentation

- The specifications have a new section awaiting confirmation: Aim at, the outer patch corners, with its texts.

### Internal

- i1iO table: with Patch centres every line sent is the line 4.3.70 sends (compared on the simulated table). With the Beta off nothing changes for any instrument.

### Known issues

- Aiming at the outer corners has not been tried on a real table yet. Whether a corner is aimed more exactly than a centre is not measured yet: the app log of one page aimed both ways would show it.
- The new texts of this version are shown as proposed texts and may still be reworded.

## v4.3.70

**i1iO table (Beta): measure only the strips you name. i1iSis (Beta): a chart larger than the model can feed is printed as pieces on one sheet.**

### New

- **i1iO table (Beta): "Only these strips".** In Guided and Manual, for a table chart, a tick box and a field name the strips the table reads, for example `A-G, K, Z`, `A-G+K`, `a-c` or `V-AB` across pages. Each strip is read whole, in one move or patch by patch as "Patch-by-patch mode (-p)" says, and pages without a named strip are never laid or aimed at. If the run has a measurement already, only the named strips' readings are replaced and everything else stays; the earlier files go to old/ first. If it has none, the strips are saved as a part measurement that Continue Measurement completes later. A line the chart cannot read is refused with the reason before anything is written. The explanation is behind the (i).
- **i1iSis (Beta): charts larger than the model can feed are divided into pieces on one sheet.** The sheet is printed whole and cut along thin grey lines; every piece is a page of the chart with its page number, fed into the i1iSis one by one in page order. For the standard and the XL model.

### Changed

- **i1iO table (Beta): the first page says which page or piece to lay** when a session reads only some of them (Only these strips, a refinement, a resume); with Only these strips or a refinement list the preview shows that page too.
- **i1iO table (Beta), dual scan: a Save keeps the earlier M1 and M2 files and the pass record in old/** beside the earlier measurement, so a replaced dual measurement can be restored completely.
- **i1iO table (Beta): the window after a re-read says "your updated ICC profile" only when the run has a profile.**

### Documentation

- The specifications have new sections awaiting confirmation: the texts of Only these strips, the first page when only some pages are read, and the i1iSis pieces.

### Internal

- Dependency pins: PyQt6 and PyQt6-WebEngine stay below 6.12. A fresh install of the lower bounds pulled PyQt6 6.12.1, which drops PyQt6.QtPdf from the wheel, changes font metrics and crashed ColorSync in the tests; release builds already used 6.11.0. The test tools pypdfium2 and pyobjc Quartz are now listed in the development requirements.
- i1iO table: no move, speed, aim or calibration changed; a session of named strips sends the same lines as a Refine of those strips. With the Betas off nothing changes for any instrument.

### Known issues

- A strip read without a neighbouring strip is not checked by the page check for a sheet that lies a little off where it was aimed. Such strips are named at START and in the ending.
- No real i1iSis sheet in pieces has been read yet: the pieces are tested on simulated measurements.
- The new texts of this version are shown as proposed texts and may still be reworded.

## v4.3.69

**i1iO table (Beta): a sheet that lies a few millimetres off across the rows is found, and you aim again. A dual row whose two passes do not fit keeps nothing.**

### New

- **i1iO table (Beta): after every row, ChromIQ checks whether the readings lie between two rows**, with the same check the import of i1Profiler measurements uses. When a sheet lies about 3 mm or more off across the rows from where its marks were aimed, the rows of that page read on those aims are not kept, and the page asks you to end the step and aim at the marks again. This works for strips, patch by patch and the dual scan.

### Changed

- **i1iO table (Beta), dual scan: a row whose UV pass does not fit its lamp pass keeps nothing.** Until now its lamp pass was kept as M0, also when the lamp itself had faded during the row. The row is offered to be read again, as after any failed row.
- **i1iO table (Beta), dual scan: the timing of the two passes is judged without the sheet's place along the row.** A row that lies a little further along the table than the aims say moved both timing checks towards a refusal; rows at the far end of a sheet no longer come close to one. Every timing fault the earlier checks refused is still refused.

### Documentation

- The specifications for the i1iO table have new sections awaiting confirmation: the page check, the pairing rule and the timing.

### Internal

- i1iO table: no move, speed, aim or calibration changed; nothing new is sent to the table. With the Betas off nothing changes for any instrument.

### Known issues

- A sheet that lies less than about 3 mm off across the rows is not found by the new check.
- In a rare case a good first row of a page is read again: when the step is ended after a failed row before the check could judge the rows before it.
- The new texts of this version are shown as proposed texts and may still be reworded.

## v4.3.68

**i1iO table (Beta): Return presses the green answer of the table's pop-ups, as in every other window. i1iSis import: measurements of several pages are imported and checked page by page.**

### New

- **i1iSis import: a measurement of several pages is imported.** Until now it was refused. Every page is checked on its own. ChromIQ refuses the file when pages are swapped, missing or measured twice, and asks before it files anything when the pages cannot be told apart by their colours. Please measure all pages in one go and save one measurement.

### Changed

- **i1iO table (Beta): Return and Enter press the green answer of the table's pop-ups** (guidance off), as in every other ChromIQ window. A page without a green answer, or whose answer cannot be pressed yet, takes no Return. A held key counts once. Esc still never answers with a move.

### Documentation

- The specifications for the i1iO table's keys and for the several-page i1iSis import have new sections awaiting confirmation.

### Internal

- i1iO table: no move, speed, aim or calibration changed. With the Betas off nothing changes for any instrument.
- i1iSis: every one-page import verdict of 4.3.67 is kept as a baseline test, and every chart that fits on one page imports as before.

### Known issues

- No real i1iSis measurement of several pages has been read yet: the import is tested on simulated measurements.
- The new texts of this version are shown as proposed texts and may still be reworded.

## v4.3.67

**i1iO table (Beta): safer endings and restarts, truer texts. i1iSis import: every measurement is checked, randomised or not. Create Chart: Manual shows the layout a Guided chart was really made with.**

### New

- **i1iO table (Beta): every ending offers to send the arm home.** End, X and Esc on that page mean "Not now". The computer stays awake while a table session is open.
- **i1iO table (Beta): patch by patch with the dual scan** now writes M1 and M2. A row that cannot write them ends at once, on its own page.

### Changed

- **i1iSis import: Randomise no longer decides whether a measurement is checked.** Pages, every patch once, the grid and the colours are checked on a chart that is not randomised too. What its colours cannot show is asked before anything is filed, never filed in silence. The order file must agree with the chart.
- **Create Chart: after a chart made in Guided, Manual shows the layout that chart was really made with**, and "Chart layout information" agrees. Generate in Manual with nothing changed makes the same layout. Manual's own grey steps, whites and blacks stay Manual's, and a paper chosen in Guided since then stays there.
- **i1iO table (Beta): explanations moved behind the (i).** The Compact note and the note on a sheet cut into pieces are in the (i) of "Chart layout" and of the paper. Print Chart keeps one line of what to do and has the rest behind a new (i).
- **i1iO table (Beta): "Carry on" is "Next step"**, and the texts name every button exactly. The texts for Compact, rows as strips, the dual scan and the Beta help say what a real table has done, and no more.
- **i1iO table (Beta): a table found in its aiming mode at START** is repaired only after a question, unless the arm was read at rest.

### Fixed

- **i1iO table (Beta): strip rows were refused before anything moved** when a table gave an answer outside the range seen so far. The wider range is logged.
- **i1iO table (Beta): good dual scan rows were refused for their timing.** The lamp pass has its own start time now.
- **i1iO table (Beta): a strip row that moved nothing** no longer says the arm is held where it ended, and "Read it again" is no longer offered where reading again cannot help.
- **i1iO table (Beta): a right page whose last strip is short** is imported with Randomise off, and charts without aiming crosses are described by their first patch.
- **Restore Used Chart:** a Guided chart of an i1Pro, a CR30 or a ColorMunki at triple density comes back as it was printed, its settings are shown in Manual, and ChromIQ says the redraw would change the chart only when it would.
- **Print Chart and Create Chart:** the note about the edge your printer does not print is no longer shown for a paper the printer does not know.
- **i1iSis import:** a row of equal patches is no longer taken for a slipped row, and a sheet is refused as turned only with more margin.

### Documentation

- The specifications for the i1iO table, the i1iSis import and the chart paths have new sections awaiting confirmation.

### Internal

- i1iO table: no move, speed, aim or calibration changed. With the guidance off, START asks the arm's position once before its question. With the Betas off nothing changes for any instrument.
- The check for a row of equal patches is one function shared by the i1iSis and the i1iO imports.

### Known issues

- The i1iO table texts and behaviour are tested with a simulated table and the recordings of real tables; cut pieces have not yet been measured on a real table.
- i1iO table: the check for readings taken between two patches still accepts an aim 3.5 mm off on many charts. This was so before; a fix is being studied.
- The new texts of this version are shown as proposed texts and may still be reworded.

## v4.3.66

**i1iO table (Beta): a new chart layout. Larger sheets are cut into pieces, patches can be smaller, and rows with enough different colours are checked against the chart.**

### New

- **Sheets larger than the table (Beta, off by default).** A3, A2, Tabloid and 13 x 19 inches can be chosen for the i1iO, and Manual takes any custom size up to 2000 mm, for example A1. ChromIQ prints the whole sheet with grey cut lines and measures one piece after the other. A3 holds 1056 patches, A2 2112. Every piece is a page of its own, with its own number, for example 2/4.
- **Chart layout "Compact".** Patches of 8 x 8 mm, 638 on an A4 sheet instead of 528, in Guided and in Manual. Please try it patch by patch first.
- **Free patch sizes.** Manual takes any patch from 5.5 mm and any gap and spacer the page holds. Create Chart says what a small patch can cost.
- **The row identity check.** Rows with enough different colours are checked against the chart. Rows of fewer than 12 patches, calibration charts, rows of few colours and charts without expected colours are not judged, and the log says so. A row read one or two patches beside its place is refused. When the colours do not belong to the row at all, ChromIQ asks whether the right sheet lies on the table and keeps nothing until you answer. When the sheet was wrong, was moved or lies beside its place, the arm goes to its resting place and ChromIQ asks you to aim at the marks again.
- **The run's chart notes and the {logo} placeholder** are now printed on i1iO charts, on every piece, on the line with the chart's name. They cost no patch.
- **Print Chart shows and prints the whole sheets** of such a chart, with a note how to cut and lay them. ChromIQ builds the sheets again when they are missing or do not fit the pieces, and prints nothing when it cannot.

### Changed

- **Cut the sheet first.** On a chart in pieces the table window says which piece to lay, and speaks of pieces everywhere.
- **One way to end.** The page between two pages of a table measurement had "End measurement" twice; it is now only in the window's footer.
- **The i1iO's printer edge note** speaks only of a paper the printer has. Before, A2 on an A3+ printer was judged by A4, and the note said the aiming crosses would be cut off.
- **Notes on an i1iO chart** no longer bring a warning about the right edge of the sheet, where nothing is printed.
- **A chart whose patches are longer than 20 mm keeps its aiming crosses**, so that the arm never drives far past a place you aimed at.
- **Row speed above 1.00 is not used** for charts with patches shorter than 9.5 mm, and ChromIQ says so.

### Fixed

- **A line break in the Sheet text of an i1iO chart** stopped Generate, or left the whole line off. It prints as a space now.
- **A chart of a newer ChromIQ, or one whose record is damaged,** is no longer read by guess: Create Chart and START say what is wrong, and the arm does not move. START also looks whether every place in the chart's file lies on its page.
- **Little windows with one button** could appear beside ChromIQ for a moment while the i1iO table's pages changed.

### Internal

- With the Beta off, and for every other instrument, nothing changes. A default i1iO chart of one page has the same patches at the same places, the same `.ti2` and the same page image as in 4.3.65. Its page changes when it carries chart notes or {logo}, or when its patches are longer than 20 mm and the crosses are switched off. The files that describe the layout (`.i1io.json`, `.channels.json`) have new fields.
- The printed sheets are in the run's exports folder and can always be deleted.

### Known issues

- Tested with a simulated table only. Nobody has yet cut a sheet and measured its pieces on a real table, and rows of patches under 10 mm have not been read on one either.
- Very large sheets at high resolution are refused when drawing or printing them would take more than about 9 GB of memory.
- The new texts of this version are shown as proposed texts and may still be reworded.

## v4.3.65

**Tools > Read single patches: with the matching Beta on, every reading keeps M0, M1 and M2, for the X-Rite i1Pro 3 and for the i1Pro 2.**

### New

- **Every reading keeps M0, M1 and M2 (Beta, off by default).** With "X-Rite i1Pro 3 and i1Pro 2: keep M0, M1 and M2 from every scan" on, an i1Pro 3 in Tools > Read single patches gives all three from one press. ChromIQ's own reading program does this; nothing new is sent to the instrument.
- **M1 and M2 single readings for the i1Pro 2 (Beta, off by default).** They need the i1Pro 2 dual scan Beta as well, and follow its setting "always" or "only for M1 or M2". One press reads the spot with the lamp and then with the UV light, so please hold the instrument still until it is done. This session always calibrates first, and the white tile is also read with the UV light.
- **"Show the readings in" above the list** switches the whole list between M0, M1 and M2 at any time, without measuring again. A reading that has only one condition keeps showing that one.
- **One line tells you where to look.** With an i1Pro or i1Pro 2 connected, the first Beta on and the dual scan off, the window says that M1 and M2 need the dual scan.

### Changed

- **Average and Save know all three conditions.** An average is made for each condition the selected readings share. Saving a list whose readings keep several conditions writes one .ti3 file per condition; the .csv file holds what the list shows.
- **Russian and Ukrainian:** the "Build Profile" button now uses the same words as the tab.

### Fixed

- **Create Chart, Barbieri Spectro 100xy Beta:** the ready-made sizes box and its list no longer cut long names; the box spans the whole group and wraps the chosen name, and the list is as wide as its longest name.
- **Create Chart, Barbieri Spectro 100xy Beta: the paper you pick is the paper you keep.** A ready-made size picked in Manual, and a film frame chosen in Guided, now keep their exact paper. Before, Manual could come back as A4 portrait, as an A4 page at 2032 ppi, or as 234 x 196 mm. If you saved such a size as your defaults, please pick it once more and save again.

### Internal

- With these Betas off, Tools > Read single patches uses ArgyllCMS spotread exactly as before, including the condition choice for the i1Pro 3.

### Known issues

- Tested with simulated instruments only. Keeping all three conditions has not yet been tried on a real i1Pro 3, and reading single patches in M1 and M2 has not yet been tried on a real i1Pro 2.
- M1 and M2 of the i1Pro 2 are worked out by ChromIQ from the two readings. ArgyllCMS itself has no M1 or M2 for this instrument.
- The new texts of this version are shown as proposed texts and may still be reworded.

## v4.3.64

**i1iO table (Beta) with the i1Pro 2 dual scan (Beta): rows are no longer refused for a calibration that was not found again.**

### Fixed

- **Every row was refused with "calibration not kept".** The reading program for a row could not find the UV calibration it had just made, because a clock value is only known after a first reading in a new process. ChromIQ now finds it, still only for the same white, mode and integration.
- **A refused calibration now names its reason in the app log.**
- **The misleading "calibration is about to run out" sentence is replaced** by one that says the reading program could not find the calibration again and that the instrument is calibrated again first.
- Tested on a simulated instrument and table; not yet on a real table.

### Known issues

- The new texts of this version are shown as proposed texts and may still be reworded.

## v4.3.63

**Barbieri Spectro 100xy (Beta): import Spectro32's measurement files in the Measure tab.**

### New

- **Import Spectro32's measurement files (Beta, off by default).** With the Barbieri Spectro 100xy Beta on, the Measure tab can IMPORT the files Spectro32 writes, for a Barbieri chart run. It works for profile runs and for verification runs.
- **Readings are matched to the patches by reading order.** ChromIQ keeps the spectra, works out the colour the way ArgyllCMS does, and cross-checks it against the values Spectro32 wrote itself.
- **ChromIQ checks how the sheet lay.** A sheet that was mirrored, upside down, turned, or aimed one patch off is refused, and the reason is shown. When ChromIQ cannot tell, it asks you. Cancel is the default, and if you answer Import, that answer is recorded in the file.
- **Transmission imports preselect the Media Type "Transparent" in Build Profile.**

### Internal

- The website deploy now runs in two steps (build, then deploy), as GitHub's own template does, because the single step sometimes failed to find its own upload.
- The file reading is adapted from the converter shared by the device owner (credit: LVTguru, GPL-3.0).

### Known issues

- This is a Beta. It was tested with synthetic files and the geometry of one real reflective run, not yet with a real transmission file or a multi-page run.
- Gateway files and averaging several imports come in later versions.
- The new texts of this version are shown as proposed texts and may still be reworded.

## v4.3.62

**Tools > Read single patches: choose the measurement condition (M0, M1 or M2) for the X-Rite i1Pro 3.**

### Changed

- **A "Measurement condition" row in Tools > Read single patches (M0 / M1 / M2).** It is for everyone and is not a Beta. It appears only when an X-Rite i1Pro 3 is connected and the mode is Reflective. You choose one condition for the whole session before you press Start; the row is greyed while the session runs.
- **Each reading records its condition.** Readings of different conditions are never averaged together. If your list holds readings of more than one condition, saving it writes one .ti3 file per condition. Before ChromIQ replaces .ti3 files from an earlier save, it asks you.
- **An instrument that does not support the setting** is started again without it, and a short note tells you so. Nothing you have read is lost. Other instruments see no change.

### Known issues

- Tested with a simulated instrument, not yet on a real i1Pro 3.
- M1 and M2 for the i1Pro 2 (through the dual scan Beta) and keeping all three conditions for every reading come in later versions.
- The new texts of this version are shown as proposed texts and may still be reworded.

## v4.3.61

**A new Beta: charts for the Barbieri Spectro 100xy. One Spanish button no longer reads like "Log in".**

### Added

- **Barbieri Spectro 100xy charts (Beta, Preferences > Beta, off by default).** A new instrument entry, "Barbieri Spectro 100xy", in Guided and Manual. ChromIQ lays out a plain grid of patches sized for the measuring opening you choose (3 mm reflection or transmission, 0.5 mm transmission, 6 mm reflection of the second model). The chart has marks at the four corners of the patch grid, two thin ticks that cross at the upper-right patch where Spectro32 is aimed, and a few check patches at the corners for a later check of how the sheet lay. Beside the chart ChromIQ shows the numbers to type into Spectro32 (the R line in 0.1 mm) or Gateway, the patch area, the pages and the estimated reading time. Rows and columns above 99 are reported.
- **Ready-made sizes (Manual).** A4 and Letter in one pass, Barbieri's 225 x 180 mm standard area, the full reading area and two film frames. Each size gives exact numbers for Spectro32 and for Gateway.
- **Guided with the 0.5 mm opening** offers only the film frames. Without the page-output Beta they are greyed.
- **Start steps.** Start explains, step by step, how to measure the chart in Spectro32. The steps describe only the marks that are actually printed on your chart.
- **Measuring and bringing the measurement back.** Measuring is done in Barbieri's own software. Bringing the measurement back into ChromIQ comes in a later version.

### Fixed

- **Spanish:** the "Start session" button now reads "Comenzar la sesión" and no longer sounds like "Log in".

### Known issues

- This is a Beta. Nothing has been tested on a real Spectro 100xy yet.
- The new texts of this version are shown as proposed texts and may still be reworded.

## v4.3.60

**Tools > Read single patches now warns you when a calibration looks wrong, and you can calibrate again without ending the session.**

### Changed

- **A warning after a doubtful calibration.** In Read single patches, ChromIQ now checks every reflective reading. If a reading is lighter than a print can be (an average of 530 to 700 nm above 102 % of a perfect white), or if the instrument's sensor is saturated, a window tells you, once per calibration, and offers "Calibrate again" or "Carry on measuring". Your readings are never changed or dropped. A much too weak calibration and a saturated sensor are caught. A calibration that is only slightly weak may not be caught, so the Calibration Complete window now has a tip (see below).
- **A Calibrate button.** The Read single patches window now has a Calibrate button, so you can calibrate the instrument again without ending the session.
- **A tip in the Calibration Complete window:** read the bare paper first. It should not read lighter than it did in earlier sessions. If it does, calibrate again.

### Known issues

- The new texts of this version are shown as proposed texts and may still be reworded.

## v4.3.59

**Only one ChromIQ can run at a time now, so two windows can never write the same project or settings. A false warning after a good calibration is fixed, and the log says more about the i1iO table and the i1Pro 2.**

### Changed

- **One ChromIQ at a time.** If you start ChromIQ a second time, the window that is already open comes to the front and the second start quits. This way two windows can never write the same project or the same settings. A message appears only if the running ChromIQ cannot be reached: "ChromIQ is already running. Switch to its window, or close it and start ChromIQ again."
- **For the i1iO table and the i1Pro 2 (beta): the app log and the table's session log now say which wavelength offset the instrument uses, and where it came from:** a fresh calibration, the saved calibration or the factory values. This is reporting only. Nothing sent to the instrument changes.

### Fixed

- **The false warning "No response from chartread after sending a key" no longer appears after a calibration that worked.**
- **Diagnostics: log lines are no longer tagged with the wrong message when a file name is long.**
- **The helper program that reads charts no longer carries a build path.**

### Known issues

- The new texts of this version are shown as proposed texts and may still be reworded.
- The one-window check has been tested on macOS only so far.

## v4.3.58

**For the X-Rite i1Pro 2 and ES-2000 dual scan (beta): since 4.3.48 the dual scan skipped the instrument's wavelength calibration at its start, so all its readings (M0, M1 and M2) were shifted by about 1 nm. This is fixed: the dual scan now calibrates like a normal session. Measurements made with the dual scan in 4.3.48 to 4.3.57 carry this shift. If you build profiles from them, measuring again with 4.3.58 is worth it.**

### Fixed

- **The dual scan now makes the instrument's wavelength calibration at the start of a session,** as every normal session does. Before, it only did the white calibration, so the readings used a wavelength setting that was not freshly measured. All readings of the dual scan (M0, M1 and M2) were shifted by about 1 nm. Typically that is 0.3 to 0.5 dE00. It shows most on greys mixed from inks and on some saturated colours, and least on paper white. The fix sends only what a normal session already sends. Nothing else changes on screen. This applies to the dual scan by hand with the i1Pro 2 or ES-2000. Patch by patch readings and the i1iO table were not affected by this calibration fault.
- **After a first pass that did not read, no second pass is asked any more** (i1Pro 2 dual scan by hand, strips). Before, ChromIQ asked for the second pass of a strip whose first pass had not read. Now it tells you to press the button of the instrument once, briefly, and then to read pass 1 again. The instrument needs that one press to finish the strip, and ChromIQ uses nothing from it. “Use Anyway” and “Keep it” work as before.

### Changed

- **Every START writes to the app log whether it ran in Guided or Manual.** One line, “measure start: module guided” or “measure start: module manual”, so the log shows which Measure module a start came from.
- **The help of “Wait for further presses” mentions the dual scan.** The one press asked for after a first pass that did not read waits this long too, before ChromIQ asks for pass 1 again.
- **The release now attaches the libusb source and its licence note by itself.**

### Known issues

- Dual scan measurements from 4.3.48 to 4.3.57 keep their shift. ChromIQ does not change them afterwards.
- The new and changed texts of this version are shown as proposed texts and may still be reworded.

## v4.3.57

**For everyone who makes charts: margins can now be as large as the paper allows, other layout limits follow the page too, and a layout that cannot fit is refused in plain words. Charts laid out from a profile's gamut are made 2 to 4.6 times faster, with the same result. For owners of an X-Rite i1iO 2 table who try the beta option “X-Rite i1iO support”: the dual scan with rows as strips, which stopped with an error on a real table, now runs, and several things that went wrong on a real table are fixed. This is the first time that dual scan reaches a real table, so it is still a beta: please read the known issues at the end.**

### New

- **The “Show the table's log” button in the table window** opens the table's log in one press, with the table's answers about its mode in it. Only with the beta option “X-Rite i1iO support” on.
- **The app log says more about the table.** Where the arm stood before a homing, the speed the table answered for rows, and the table's answers about its mode are now in the app log. An unexpected error is logged with its message and the line of code it came from, not only its type.
- **A power-switch line on every countdown.** With the guidance off, the countdown before the arm moves now ends with “To stop the arm at once, switch the table off at its power switch.”
- **If a layout cannot fit, ChromIQ says why.** The new refusals say in words what leaves no room on the paper and what to change: margins, clip border, gaps between patches, a chart offset that moves patches off the paper, helper markers that would meet, a text distance larger than the paper, strip letters printed off the paper.

### Changed

- **Margins can be any size that still leaves room on the paper.** The old caps are gone for every instrument. The only limit is the page, up to 2000 mm, and a margin that leaves no room for even one strip or one patch is refused in words, with a red outline on the box. Instrument Limits margins go up to 2000 mm too.
- **Other layout limits follow the page as well.** The number of pages goes up to 999, the area grid up to 2000, and patch and chart sizes up to the page, where a plain refusal says when they do not fit.
- **A chart offset that runs patches off the paper is now refused.** Before, such a chart was made and printed with patches missing. If you have a saved chart with a large offset, Generate now tells you and asks for a smaller one. A negative offset on an i1iSis chart is refused too, and a notes band that does not fit in the header is refused instead of being cut down.
- **A faster gamut-based layout.** Charts laid out from a profile's gamut are made 2 to 4.6 times faster (measured on four profiles with 40 to 4000 patches), and the chart is the same, patch for patch. The i1iSis chart layout also remembers its label measurements instead of making them again.
- **The help of “Suppress warning messages (-S)” names the two warnings it really turns off** while you read a chart.
- **The run button of Apply Calibration reads what the mode does:** “Remove Calibration” or “Check Calibration”, with matching progress texts.
- **The app log's dual pass line shows the two alignment values in scientific form,** so they no longer read as 0.
- **The Measure log and the strip error window no longer show “(No device error)”.**
- **Switching “Guided, step by step measurement” on or off needs no restart.** The change counts from the next START MEASUREMENT, and the help says so.

### Fixed

- **“Measured from Preview” showed the previous project's chart** after you opened another project. It now follows the project you opened.
- **Typed values in margin boxes that were greyed out by “Use instrument margins” still reached Generate.** They no longer count while the tick is on, and the chart gets the value the greyed box shows.
- **A START no longer changes your Measure settings** (table, with the beta option on). The settings of the target were loaded over the tab at every START, so ticks you had set could change by themselves. A table START also stores the Measure settings, as a hand START does.

Only with the beta option “X-Rite i1iO support” on:

- **The dual scan with rows as strips stopped with an error at the start on a real table.** It now starts. The dual scan also uses the white tile the calibration was made on, and with the dual scan the place of the calibration is decided before the calibration is read.
- **An arm that creeps by itself no longer gets refused.** A held arm can move a little on its own. A small move is now accepted. A bigger move makes ChromIQ ask again (up to two times), and says how far the arm moved. “Not now” to that question is not counted as a failed homing. The start and end of a strip row follow the same rule. The second pass of a dual scan must still start within 0.5 mm of its place, because its readings are placed from that start; if it does not, it stops cleanly before it moves, and the row keeps its normal reading and can be read again.
- **The button of the instrument is offered only when ChromIQ is listening.** If it is not, the page says to press “Aimed” on the screen.
- **The aiming crosses never move a patch.** Switching them off no longer changes where the patches are, and a chart with an automatic patch count no longer gets a different colour set. The margins stay as they are, and the default alignment is the centre with and without the crosses. A page whose corner patches lie too close together keeps its crosses; if there is no room for them, Generate warns or refuses. Charts printed before measure as they did.
- **The page labels in the table window can now be selected and copied.**

### Known issues

- **The dual scan with rows as strips has not yet been read on a real table to the end.** It stopped before the first row on a real table until this version, so everything after that point has run on a simulated table only. Please keep the power switch in reach.
- **The limits of the held arm (1.3 mm that a held arm moves by itself, 3 mm before ChromIQ asks again) come from one real table.** Other tables may behave differently.
- **A strip row is accepted within 1.3 mm of its planned start, and the row placement check then confirms each patch's place.** The second pass of a dual scan is held to 0.5 mm.
- **Aiming at the corner patches instead of the crosses** needs about 86 mm between the corner patches across the rows. On a narrow page with many near-white patches the crosses are therefore kept on more pages.
- The new and changed texts of this version are shown as proposed texts and may still be reworded.

## v4.3.56

**For owners of an X-Rite i1iO 2 table who try the beta option “X-Rite i1iO support”: a measurement that replaced an earlier one left the arm over the sheet and the table in its aiming mode, and after that ChromIQ refused the table at every START. This is fixed, and START now puts such a table right by itself: it brings the arm home and ends the aiming mode, the way X-Rite's own software does. The aim is that you never need X-Rite's software to finish a measurement, bring the arm home or free the table. This was built from recordings of X-Rite's software and tested on a simulated table only, not yet on a real one: please read the known issues at the end. Nothing else changes in this version: measuring by hand, profiles and the i1Pro 2 dual scan are as in 4.3.55.**

### New

Only with the beta option “X-Rite i1iO support” on:

- **Two careful offers for table states ChromIQ has never seen.** When the table's four answers about its aiming mode do not agree with each other, ChromIQ says so, and the page offers “Try to bring the arm home” besides End measurement. When a table that was just switched on gives a first answer ChromIQ has not seen before, but one that looks like a just-switched-on table, ChromIQ says so and offers the usual start-up. In both cases the page says what is not known, and the arm moves only if you choose it there, after you take your hands away. “Not now” moves nothing.
- **The app log says more about the table.** Every START writes what the table answered about its state and what ChromIQ did about it. Every ending writes how the measurement ended and in which state it left the table.

### Changed

Only with the beta option “X-Rite i1iO support” on:

- **The way home is the one recorded from X-Rite's software.** From the far side of the table and from the strip at the back, the arm first moves towards the middle of the table and then goes home. From everywhere else it goes straight home. The arm at the back of the table is no longer a place ChromIQ cannot bring it home from.
- **No text sends you to X-Rite's software any more** to finish a measurement, bring the arm home or free the table. Measuring in i1Profiler and bringing the measurement back with IMPORT works as before.

### Fixed

Only with the beta option “X-Rite i1iO support” on:

- **A measurement that replaced an earlier one in the same run did not bring the arm home** (found on a real table). The page was saved, but the arm stayed over the sheet and the table stayed in its aiming mode, and the next START refused the table. Now every way of saving or ending a page ends with the homing, as the normal end of a page already did.
- **A table left in its aiming mode was refused at every later START.** This could happen after Stop with “Leave it there”, a closed window, quitting ChromIQ, an error or a lost connection, and switching the table off and on again did not help. Now START puts it right: it asks you to take your hands away, brings the arm home the way X-Rite's software does, ends the aiming mode and then goes on with the measurement. “Not now” moves nothing, and the next START offers the same again.

### Known issues

- **Nothing of this version has run on a real table yet.** It was built from recordings of X-Rite's software and tested on a simulated table. A real table still has to show what it answers about its aiming mode in the state a tester's table was found in, that the homing of a free arm in the aiming mode works at START, whether that mode survives every switching off and on, and how long the way home through the middle of the table takes.
- **Two cases remain that ChromIQ cannot solve by itself.** If bringing the arm home at START fails every time, or the table gives an answer about its state that ChromIQ has never seen and that does not look like a just-switched-on table, ChromIQ moves nothing more. Its page says to switch the table off at its power switch, to press START MEASUREMENT again, and, if it happens again, to send us the log of that measurement. Please do not force the arm by hand.
- **Reading rows as strips has still not run on a real table.** A row read wrong in a tester's 4.3.54 measurement (rows as strips) is not explained yet, because its log has not reached us.
- The new and changed texts of this version are shown as proposed texts and may still be reworded.

## v4.3.55

**For everyone who uses Check & Refine: “Analyse Profile Quality” now checks a profile with the colour settings it was built with (observer, illuminant and FWA compensation). Before, it used the settings on its own tab, and a profile built with other settings looked much worse than it is. Apply Calibration's “Remove” and “Check” work now; they never did with ArgyllCMS 3.5.0. For owners of an X-Rite i1Pro 2: the lamp wait before a dark reading is now 1.10 s instead of 1.5 s, and in the dual scan (beta) the second pass with the UV light is no longer refused as “too fast” at a pace the first pass accepts. The dual scan changes were tested by replaying recorded passes of a real instrument, not yet on a real instrument in this form: please read the known issues at the end.**

### New

- **Every profile build records the colour settings it used.** The observer, the illuminant and the FWA compensation of each build are kept in the run's files, together with which profile file they belong to. Check & Refine, Tools > Verify profile and Tools > Inspect a measurement read them from there.
- **The app log says more about colour settings.** Every change of “CIE Observer (-o)”, “Illuminant (-i)” and “FWA compensation (-f)” on the Build Profile and Check & Refine tabs is written into the app log, with the old value, the new value and where the change came from (you, a preset, the saved defaults or the target's stored settings). Each profile check writes which settings it used.

Only with the beta option “X-Rite i1Pro 2: also M1 and M2, by a dual scan (beta, first try)” on, measuring by hand:

- **After each strip, ChromIQ shows the pace of both passes.** The line says how many seconds each pass took and how many readings the emptiest patch got in the second pass, against the number ChromIQ needs. When that is close to the limit, it says so, so you can go a little slower on the next strips.
- **The app log records each dual scan strip:** the pace of both passes, the readings per patch, and how the second pass was lined up with the first.

### Changed

- **The lamp wait of the X-Rite i1Pro 2 is now 1.10 s.** This is how long ChromIQ waits after the lamp goes out before a dark reading. X-Rite's i1Profiler was recorded waiting 1.06 s, and a tester's real readings with gaps from 1.03 s showed no effect. It applies to every reading of an i1Pro 2 (also the EFI ES-2000 and the i1Basic Pro 2) with ChromIQ's own chart-reading engine, also on the i1iO table, whether or not a beta option is on. The original i1Pro keeps 1.5 s. Preferences > Beta now has two fields instead of one: “X-Rite i1Pro (not the i1Pro 2): lamp wait before a reading (beta):” and “X-Rite i1Pro 2: lamp wait before a reading (beta):”. If you had set the old field to something other than 1.5 s yourself, your value is kept for both.

Only with the beta option “X-Rite i1Pro 2: also M1 and M2, by a dual scan (beta, first try)” on, measuring by hand:

- **A refused second pass says by how much.** “The second pass (UV light) was too fast” now says how many readings the emptiest patch got, how many ChromIQ needs, and about how long to take for the pass next time.
- **One verdict per strip.** A dual scan strip now gets one message about its pace, from the rule that decides the second pass. Before, the general pace check could also say “Too fast” about the second pass by the first pass's rule, while the second pass had readings to spare.
- **A new refusal: “The second pass (UV light) did not line up with the first”.** It comes when the second pass lies too far from the first along the ruler, for example because the instrument was lifted, tilted or pressed differently on the way back. Both passes are then read again, as with every refused pass.

### Fixed

- **“Analyse Profile Quality” (Check & Refine) checked a profile with other colour settings than it was built with.** It always used the observer, illuminant and FWA compensation set on its own tab (by default the CIE 1931 2° observer, D50, FWA off), also for a profile built with others. The numbers then looked much worse than the profile is: a profile built with the CIE 2015 2° observer showed an average of 1.6 instead of 0.34, and Guided Refinement asked for strips to be read again that were fine. This was found from a tester's files in GitHub issue 217. Now, for a measurement with spectral readings, the check uses the settings the profile was built with. When the tab is set to something else, it asks first: “Use the profile's settings” (the default) or “Check with my settings”, and a check with your own settings says so in the result window and in the saved report. Tools > Verify profile and Tools > Inspect a measurement follow the profile's settings too. ChromIQ only knows the settings of a profile built with 4.3.55 or later. For a profile built with an earlier version, the check uses the tab's settings as before and the tab's log says so. If you built a profile with an observer, illuminant or FWA setting other than the defaults and checked it in an earlier version, check it again: either build it again with 4.3.55, or set the same three settings on the Check & Refine tab before you check.
- **Apply Calibration: “Remove calibration from profile (-u)” and “Check calibration (no file written) (-c)” never worked with ArgyllCMS 3.5.0.** ChromIQ passed the calibration file to both, and ArgyllCMS refused it. Both work now, and “Check” says whether the profile has a calibration applied. The button still reads “APPLY CALIBRATION” in these two modes.
- **i1Pro 2 dual scan (beta): the second pass (UV light) was refused as “too fast” at a pace the first pass accepts.** On one tester's instrument this happened to about one second pass in three, and each refusal meant reading both passes again. ChromIQ's own rule for the second pass was stricter than it needed to be. Now the second pass is first lined up with the first pass along the ruler, and then the whole clean middle of each patch counts. Replayed on recorded passes of a real instrument, the second pass is now first refused at about 1.7 times the recorded pace, where 4.3.54 refused it at about 1.05 times, and the values are as accurate as before. A strip whose passes cannot be lined up is read as in 4.3.54.

### Known issues

- **The dual scan changes of this version have not run on a real instrument in this form.** They were tested by replaying recorded passes of one real i1Pro 2 and on a simulated instrument. The app log now records how each strip was lined up, so the first real measurements will show how often it works.
- **On some papers the second pass cannot be lined up, and then nothing is gained.** Lining up uses the readings at 380 to 400 nm. When paper and inks look alike there, as can happen on brightened papers, the strip is read as in 4.3.54: the same accuracy as 4.3.54, and the same “too fast” limit.
- **The lamp wait of 1.10 s was tested on one tester's i1Pro 2 only.** If you see unusual dark readings or calibration problems with an i1Pro 2, set “X-Rite i1Pro 2: lamp wait before a reading (beta):” back to 1.5 s and tell us.
- **Nothing of the i1iO table changes since 4.3.49 has run on a real table yet.** On a dual scan row of the table, the second pass is still placed by timing alone, as in 4.3.54.
- The new and changed texts of this version are shown as proposed texts and may still be reworded.

## v4.3.54

**For owners of an X-Rite i1Pro 2 who try the dual scan (beta): a dual scan now starts in a run that already holds a measurement read with one pass per strip, and a new list chooses when the dual scan runs. For owners of an X-Rite i1iO 2 table who try the beta option “X-Rite i1iO support”: every row the table reads in one move is now checked against its own readings, and a new “Row speed” factor can make rows faster, with a risk that the help explains. None of this has run on a real table or a real instrument yet: please read the known issues at the end. With the beta options off, ChromIQ measures as 4.3.53 did, except for one fix for every instrument: a ticked “Refine / resume existing measurement (-r)” over a file that cannot be continued now asks first (see Fixed).**

### New

Only with the beta option “X-Rite i1Pro 2: also M1 and M2, by a dual scan (beta, first try)” on:

- **A list chooses when the dual scan runs.** It is beside the option in Preferences > Beta. “always”: every strip is read twice, and M0, M1 and M2 are saved, in MANUAL and in GUIDED. “only for M1 or M2”: in MANUAL, “Spectral filter type (-F)” decides. With M0 chosen, each strip is read once and only M0 is saved. With M1 or M2 chosen, each strip is read twice. GUIDED has no choice of condition, so there each strip is read once. When you switch the option on, the list starts on “only for M1 or M2”. If the dual scan was already on before 4.3.54, “always” is kept, so nothing changes until you choose.
- **A note before START says what will happen.** When the dual scan will not run for this measurement, the Measure tab says why before you start: M0 is chosen, GUIDED is used, the instrument is not an i1Pro 2, the chart is the calibration chart, “High resolution spectral mode (-H)” or “Skip initial calibration (-N)” is on, or the measurement you continue was read with one pass per strip. A note that takes away a dual scan you asked for comes at every start.
- **A measurement you continue goes on the way it was started.** One started with one pass per strip continues with one pass per strip, also under “always”. One started with two passes continues with two.

Only with the beta option “X-Rite i1iO support” on:

- **“Row speed”: a factor on the speed of a row read as a strip.** It is in Preferences > Beta, beside “Table charts start with “Patch-by-patch mode (-p)” ticked”, from 0.50 to 2.00, and the default is 1.00 (ChromIQ's own speeds, as in 4.3.53). The speed always stays between 40 and 168 mm/s, the range X-Rite's i1Profiler was recorded using for rows. Above 1.00, ChromIQ keeps a narrower clean border at each patch edge, so a reading near the edge can take in light from the next patch. The (i) beside the field says what this risks and what ChromIQ checks. Rows of patches 14 mm and longer already run at 168 mm/s, dual rows always run at 132 mm/s, and rows read patch by patch are not affected. The factor stays set until you set it back to 1.00.
- **A measurement read at a factor other than 1.00 says so.** Its file carries the factor and how many rows were read faster than the safe border (CHROMIQ_ROW_SPEED), and keeps it through Continue, merge and average. The measurement report names it, and one line says it at the end of the table measurement. Only the rows the measurement uses count: a row read again at 1.00 counts as read at 1.00.
- **If the table runs another speed than ChromIQ sent, that row is not used.** In every recording, the table repeated the speed it was sent. A row read again after such a refusal, or after the table refused a speed, runs at ChromIQ's own speed (factor 1.00).

### Changed

Only with the beta option “X-Rite i1iO support” on:

- **Every row read in one move is checked against its own readings.** ChromIQ uses a row only when each patch's readings clearly come from that patch and not from its edge. Otherwise it says so (“the readings did not confirm where the patches are in this row”) and offers to read the row again or patch by patch. A row read at a “Row speed” other than 1.00 is then read again at 1.00. When this happens to a second row of the same page, ChromIQ also offers to read the rest of that page patch by patch (“Rest patch by patch”). The values of a row it accepts are exactly what 4.3.53 gave, nothing new is sent to the table, and the speeds at 1.00 are unchanged. On a dual scan row, only the first pass (with the lamp) is checked. A row of identical patches cannot be placed from its own readings: it is used as in 4.3.53, and the app log says so.

### Fixed

- **A dual scan did not start in a run that already held a measurement read with one pass per strip** (i1Pro 2 dual scan, beta). Each strip was read once, and the Measure tab went on to the next strip after the first pass, without a word. Now a new measurement with the dual scan starts with two passes per strip whatever the run held before. This needs the reading program that comes with 4.3.54. Thanks to joshuaziff for the report and the app log (GitHub issue 217).
- **A ticked “Refine / resume existing measurement (-r)” over a file that cannot be continued replaced that file without asking** (every instrument). This happened when the file did not fit the chart, or when only “Refine” was ticked. The earlier file was kept in the run's “old” folder, but the window did not say so. Now one decision says whether a read continues the measurement. When it does not, you see the usual window first, and the earlier file is moved to the “old” folder before the reading starts.
- **Rows on the i1iO table could have a few patches slightly wrong** (i1iO table beta, rows read as strips). 4.3.53 placed a row's readings by timing alone. When the sheet or the print lay 1 to 2 mm away from where the aims put it, a few patches could take in light from the next patch. On rows recorded on a tester's table, 4.3.53 accepted two rows with one patch 1.1 and 2.05 dE00 off, without a warning. Every row is now checked against its own readings (see Changed). If you read rows as strips with 4.3.53, a few patches of those measurements may be slightly wrong; measurements read patch by patch are not affected.

### Known issues

- **Nothing of the i1iO table changes in this version has run on a real table,** and the dual scan fix has not run on a real instrument. The row check was tested on simulated rows and on one table's recordings.
- **The row check cannot see a sheet or an aim point that is off by a whole patch.** Every reading then comes from the clean middle of the next patch and looks right. Reading patch by patch reads the same wrong patches, so aiming at the right marks stays your part.
- **On a dual scan row, the second pass (with the UV light, for M1 and M2) is still placed by timing alone,** as in 4.3.53, with its own timing check.
- **More rows are read again than before.** The check also refuses some good rows: in our tests up to about one in five at 168 mm/s, and more on unevenly printed sheets and at slow speeds. In our tests no patch it accepted was more than about 0.5 dE00 worse than a correctly placed reading.
- **“Row speed” sends speeds between 40 and 168 mm/s that were never recorded,** but only in a measurement whose factor is not 1.00. If a table refuses such a speed, the row is read again at ChromIQ's own speed. Before you trust a fast measurement, compare it once with one at 1.00.
- The new and changed texts of this version are shown as proposed texts and may still be reworded.

## v4.3.53

**For owners of an X-Rite i1iO 2 table who try the beta option “X-Rite i1iO support”: a chart is now read in rows wherever it lies on the table, at speeds i1Profiler uses, and ChromIQ remembers each table. After the first careful time on a table, it moves without extra steps and asks fewer questions. For owners of an X-Rite i1Pro 2 who try the dual scan and the instrument lights (both beta): the blue light now blinks on the side the second pass moves towards, and four waiting times can be set in Preferences > Beta. None of this has run on a real table or a real instrument yet: please read the known issues at the end. With the beta options off, ChromIQ measures as 4.3.52 did, except for one fix for every strip instrument: with “Auto” strip recognition, a chart that names no instrument, read with an i1 Pro, is now read in both directions (see Changed). The charts ChromIQ makes and your earlier measurements and profiles do not change.**

### New

Only with the beta option “X-Rite i1iO support” on:

- **Rows are read as rows wherever the chart lies.** With “Patch-by-patch mode (-p)” not ticked, every row is read as a strip, also when it starts or ends further to the right or to the left than in the recordings, and also on a chart that you aim at its corner patches. The rows keep their full run before the first patch and after the last one, in both directions. Patch by patch uses the same area.
- **Rows are read faster, at speeds i1Profiler uses.** In the recordings, i1Profiler read the first pass of each row at one speed per chart, and the speed follows the size of the patches: 110 mm/s for patches 8.4 mm apart, 118 for 8.7 mm, 137 and 138 for 9.5 mm, 168 for 10.7 mm and more. ChromIQ starts from the same speed for the same patch size. It keeps a clean border at the edges of each patch, and this border grows with the speed, because the moment the arm starts to move is not known exactly (up to about 16 ms either way on a tester's table). So ChromIQ uses the fastest recorded speed whose border still leaves at least 3 readings in the middle of each patch. ChromIQ's own charts with 10 mm patches are read at 88 mm/s; 168 mm/s is used for patches of about 14 mm and longer. Before, ChromIQ used the slowest recorded speed, 54 mm/s. On a simulated table, one page of a tester's chart (22 rows of 24 patches) now takes about 2.4 minutes in rows, without the instrument's own waits. In 4.3.52 the same page was read patch by patch and took about 23 minutes.
- **The first time, ChromIQ goes carefully. After that it remembers.** When a row reaches a part of the table that this table's arm has not been to yet, ChromIQ first moves the arm to the row's two ends, one after the other, and checks that it got there. It remembers this for the table. The next rows and the next measurements on the same table go straight to the row, as i1Profiler does.

Only with the beta options “X-Rite i1Pro 2 and i1Pro 3: show the instrument's state with its lights (beta)” and “X-Rite i1Pro 2: also M1 and M2, by a dual scan (beta, first try)” both on, and “What the lights show” set to “Ready light and result signals (green / red)”:

- **The blue light blinks on the side the second pass moves towards.** After a first pass from left to right, the left light blinks blue, as before and as in i1Profiler. After a first pass from right to left, the right light blinks blue. When ChromIQ cannot tell the direction, it is the left light. A tester saw the left light after a pass from right to left in 4.3.52 and asked for this.

Only with the beta option “X-Rite i1Pro 2 and i1Pro 3: show the instrument's state with its lights (beta)” on, and for the lamp wait always:

- **Four waiting times in Preferences > Beta.** “i1Pro 2, wait after a light change:” was already there. New are “Dual scan, wait after the blue light:”, “Dual scan, blue light after the first pass:” and “X-Rite i1Pro and i1Pro 2: lamp wait before a reading (beta):”. Each field has an (i) that says what the wait is for, what X-Rite's i1Profiler was recorded doing, what ChromIQ used before and what can happen if the wait is too short. The defaults are the same as before: 2.1 s, 0.37 s, 0.55 s and 1.5 s. ChromIQ writes the waits into the app log at the start of every measurement.
- **The lamp wait also reaches the i1iO table's patch by patch readings.** It does not reach the table's rows: they keep the table's own waits.

### Changed

Only with the beta option “X-Rite i1iO support” on:

- **No pause after every patch.** Patch by patch, ChromIQ waited at least 1 second after each reading before the next move. i1Profiler sends the next move at once. So does ChromIQ now.
- **A reading that fails with the arm on its patch is read once more by itself.** No question, and no countdown. Only if that reading fails too does ChromIQ ask you. The measurement does not turn guided for it. This is for reading patch by patch.
- **Read a row again as often as you like.** Before, a page allowed two rows read again and five aimings. These limits are gone. You decide how often to try again.
- **Guided, step by step measurement: the “first visit” question comes once per table.** It came at almost every row of every measurement. Now it comes only for a part of the table that this table's arm has not been to yet.
- **Aims further to the right and further to the front are accepted.** If you aimed at a mark with the arm, the arm can be there. Before, ChromIQ refused marks beyond a limit that came from the recordings. On the left, beside the place where the table itself stops the arm, and in the strip at the back beside the white tile's holder, ChromIQ still sends nothing, and the page says so.
- **A sheet that lies a little turned is accepted when you read patch by patch.** Up to 30 degrees. For reading in rows, the limit stays 3 degrees.
- **When a row is still read patch by patch, the Measure tab says the true reason.** Before, it always said “too long”.
- **With “Guided, step by step measurement” off, there is no countdown before the arm goes home at the end of a page.** The countdowns after you lay a sheet and after you aim stay, because your hands were just on the table. After any answer you give in the middle of a page, the countdown with its Stop button comes again before the next movement.
- **The calibration on the table's white tile is about 6 seconds shorter.** ChromIQ reads the tile with the same connection to the instrument that made the calibration. The calibration itself is still made at every new measurement.
- **“Skip initial calibration (-N)” works as in a measurement by hand.** ChromIQ first asks the instrument whether its last calibration is still valid. Only if it is not, ChromIQ calibrates, at the resting place, before you aim.
- **After a move that did not arrive, the page names the table's power switch first.** Switch the table off and on again, then press START MEASUREMENT: ChromIQ starts the table the way i1Profiler does, and the table brings the arm home. i1Profiler 3.8.6 or older comes last, with its version limit. This is also true for the pages after a stop and for an arm left free.
- **Two status checks after the aims instead of four,** as i1Profiler sends them.
- **An arm left free (after aiming) is brought home from wherever it is,** as a held arm is. The homing is one command, and the table finds its own way home. Before, ChromIQ sent it only when the arm was inside the area where recordings had seen it, and otherwise asked you to push the arm by hand. The strip at the back beside the white tile's holder still stays out. If the table refuses the homing, ChromIQ sends nothing more, and the page names the power switch first. This has not run on a real table.

For every strip instrument:

- **Strip recognition: “Auto” now decides from the instrument you measure with when the chart names none.** A chart that names no instrument (or another one), read with an i1 Pro, lost “read in both directions” under Auto. On a chart with a fixed order, strips were then accepted in one direction only. Now Auto chooses both directions for an i1 Pro also then. When you choose a direction yourself (Auto off), nothing changes. The app log says at every start which instrument Auto decided from and whether both directions are accepted.

### Fixed

- **One reading of the free arm far out made ChromIQ forget the whole table** (i1iO table beta). The table's remembered reach was then ignored at the next start, and the careful steps came back every time. Now nothing ChromIQ learns can make the record be ignored.
- **The help of the lamp wait said it applies to every measurement.** It did not apply to the i1iO table. It now reaches the table's patch by patch readings, and the help says which readings it reaches and which not.
- **The help of the wait after the blue light now says which wait really decides.** At the defaults ArgyllCMS's lamp wait holds the second pass of a dual scan until about 1.5 s after the first pass. A shorter wait after the blue light alone does not make the second pass start sooner.

### Known issues

- **Reading in rows has never been tried with ChromIQ on a real table.** The rows use only commands i1Profiler sends, in its order and at speeds it was recorded using, but where each row runs, and which of those speeds a patch size gets, is worked out by ChromIQ. Please keep the table's power switch in reach, and send the app log after your first try.
- **None of the other table changes of this version has run on a real table either:** the faster patch by patch reading, the reading read again by itself, the careful first moves and what ChromIQ remembers, aims further out, a turned sheet, the countdown after your answers, the homing of a free arm from anywhere.
- **ChromIQ cuts a row with fewer readings per patch than before** (at least 3, before 5), counted inside a clean border that grows with the speed (0.5 mm at the least, 1.6 mm at 88 mm/s, 3 mm at 168 mm/s). Cut with readings near the patch edge, i1Profiler's own 168 mm/s rows gave one patch 6.5 dE00 wrong; with this border such a row is refused, and ChromIQ chooses a slower speed for that patch size instead. How well 3 readings agree with a patch read on its own has been checked only on simulated readings and on two recorded rows. Every reading of every row is kept beside the measurement: please compare one page read in rows with the same page read patch by patch, and send the app log.
- **Where the table's arm really ends its travel is not known.** If a move does not arrive, ChromIQ stops and sends nothing more; the arm stays where it stopped.
- **The right blue light alone has not been seen in a recording of i1Profiler.** All 23 recorded first passes ran from left to right. The right light is the same program as the left one, on the other side. It has not been tried on a real instrument.
- **Any wait shorter than its default has not been tried with ChromIQ on a real instrument.** A lamp wait that is too short may make readings slightly too dark, mostly in dark patches, without a warning. A wait after a light change or after the blue light that is too short may lose a reading. Please compare with a measurement at the defaults, and send the app log.
- The new and changed texts of this version are shown as proposed texts and may still be reworded.

## v4.3.52

**For owners of an X-Rite i1iO 2 table who try the beta option “X-Rite i1iO support”: when a measurement starts and the arm is not at its resting place, ChromIQ now offers to bring it home from where it is, with the table's own homing, as i1Profiler does at its own start. Two new sub-options let you measure without the step-by-step guidance and keep a shorter table log. For owners of an X-Rite i1Pro 2 who try the dual scan and the instrument lights (both beta): the left light now pulses blue when the second pass of a strip is due, as in i1Profiler, and you can set how long ChromIQ waits after a light change. None of this has run on a real table or a real instrument yet: please read the known issues at the end. With the beta options off, ChromIQ measures as 4.3.51 did, and the charts it makes, your measurements and your profiles do not change.**

### New

Only with the beta option “X-Rite i1iO support” on:

- **Two sub-options in Preferences > Beta, under “X-Rite i1iO support”: “Guided, step by step measurement” and “Keep the table's detailed log”.** Both are on at first. They are greyed while “X-Rite i1iO support” is off.
  - With the guidance off, ChromIQ asks only what it cannot know: your aims, a row that could not be read, the end of a measurement that is not complete, and any page about a problem. Before each first movement it shows a countdown of 3 seconds with a large Stop button, and it plays a sound when “Play sounds during measurement” is on. After a Stop, a problem or a fault, ChromIQ asks every question again for the rest of that measurement.
  - With the detailed log off, the session log keeps one short line per movement. When something stops or goes wrong, it writes everything.
  - The tick on the first page and the offer on the last page of a table measurement change the same setting as Preferences > Beta.

Only with the beta options “X-Rite i1Pro 2 and i1Pro 3: show the instrument's state with its lights (beta)” and “X-Rite i1Pro 2: also M1 and M2, by a dual scan (beta, first try)” both on, and “What the lights show” set to “Ready light and result signals (green / red)”:

- **The blue light for the second pass.** After the first pass of a strip, the i1Pro 2's left light pulses blue, as with X-Rite's i1Profiler. It means: the second pass of this strip is due. You can read the second pass in either direction, as before. If you press the button before the blue light comes, ChromIQ leaves it out for that strip. Green or red follows after the second pass. After the blue light ChromIQ waits 0.37 s before the second pass can start. So press the button, keep the instrument still until it beeps, then slide.

Only with the beta option “X-Rite i1Pro 2 and i1Pro 3: show the instrument's state with its lights (beta)” on:

- **“i1Pro 2, wait after a light change:” in Preferences > Beta.** This is how long ChromIQ waits after the i1Pro 2's light changed before it lets the instrument measure. You can set 0 to 10 s, in steps of 0.05 s. The default stays 2.1 s, as before. The line under the field and its (i) say what X-Rite's i1Profiler was recorded doing (about 0.37 s at the least, about 0.46 s as a rule) and what can happen if the wait is too short. ChromIQ writes the wait into the app log. The i1Pro 3 does not wait.

### Changed

Only with the beta option “X-Rite i1iO support” on:

- **When a measurement starts and the arm is not at its resting place, ChromIQ offers to bring it home from where it is.** This has not been tried on a real table yet.
  - The page “The arm is not at its resting place” says that ChromIQ can bring the arm home and asks you to take your hands away. Press “Bring the arm home, my hands are away”, or “Not now”: then nothing moves.
  - ChromIQ sends the table's own homing, the same commands i1Profiler sends when it starts, and then checks that the arm is at its resting place. Then the measurement starts.
  - The rules of 4.3.51 that depended on where the arm was (the narrow line in front of the resting place, the area about 12 to 25 cm out, the “try” over the rest of the table) are gone. One place is left: at the back of the table, beside the holder of the white tile, ChromIQ moves nothing and says what you can do.
- **A table that was just switched on is started, whatever you answered about the arm.** Its start-up is the table's own, so the question whether the arm is at its resting place no longer changes anything and is not asked. If the arm is still not at its resting place after the start-up, ChromIQ offers to bring it home as above.
- **“Bring the arm home” after a Stop or a problem goes straight home** from where the arm is, as i1Profiler ends a measurement. Before, ChromIQ first moved the arm back along the way it came when it was in front of the measuring area.
- **When the homing does not bring the arm home**, ChromIQ sends nothing more. The page “The arm did not get home” says what you can do, with the table's power switch first and i1Profiler last.
- **The pages for an arm left away from its resting place after a measurement, and for a table still in its aiming mode, name the table's power switch first** and i1Profiler last, with its version limit. Before, i1Profiler was the only way out they named.
- **The line under “Patch-by-patch mode (-p)” is shorter.** With rows (the box not ticked) it says that reading in rows has not been tried on a real table yet. Once a measurement in rows has been completed on the table you connected last, it is no longer shown for that table.
- **The consent page asks once more** (its version 4), with “Guided, step by step measurement” ticked, also if you had switched off the earlier question.
- **A table pop-up widens so that its answers stay side by side**, up to 1000 pixels and the width of your screen. Before, a pop-up kept the width of the Measure tab's left column and put its buttons under each other when they did not fit, in English on 6 pages and in German on 15.

Only with the beta option “X-Rite i1Pro 2: also M1 and M2, by a dual scan (beta, first try)” on:

- **When the first pass of a strip did not read, ChromIQ says so at once.** The status line then shows “Strip A: pass 1 did not read. Read pass 2 anyway” (with the strip's letter), and you hear the “Strip read failed” sound. Read the second pass anyway, because it closes the strip, and then read both passes of that strip again. Nothing new is sent to the instrument.

### Fixed

- **The strip marks on an imported chart whose strips stand apart.** With an imported chart file and its TIFF where the strips stand apart and the strip letters are not in a band above them, the chart preview drew every strip inside the first one. The marks for the strip to read, for a click and for the mouse pointer used the same wrong places. ChromIQ now finds the strips on the page itself in such a chart. Charts that ChromIQ drew right before are drawn as before.
- **The chart preview follows a fast table reading** (i1iO table beta). When many changes came quickly, the preview was redrawn only at the end. Now it is redrawn about every 80 milliseconds while they come.

### Known issues

- **None of the table's new START behaviour has run on a real table with the arm out.** The homing from far out is the table's own, and i1Profiler was recorded sending it from 76 mm out. ChromIQ has sent it only to a simulated table. Keep the power switch in reach.
- **A table measurement with “Guided, step by step measurement” off has not run on a real table yet.** It has run only on a simulated table.
- **What a real table does when its homing starts at an end of the arm's travel is not known.** No recording shows it.
- **A table that is still in its aiming mode** (for example after a measurement ended with the arm left out) is not moved. ChromIQ sends nothing that could move the arm, and the page “The table is still in its aiming mode” says what you can do. No recording shows i1Profiler finding a table in that mode.
- **A table that was just switched on with the arm out:** no recording shows the table's start-up from there. If the arm is not near its resting place afterwards, ChromIQ offers to bring it home as above. If that does not work, it stops.
- **The blue light of the i1Pro 2 dual scan and ChromIQ's 0.37 s wait after it have not been tried on a real instrument.** The wait is a little longer than the shortest one i1Profiler was recorded using. If it is still too short for an instrument, the second pass of that strip is lost and ChromIQ says so. M1 and M2 then stop for the rest of that measurement, and M0 is still measured. If you would rather not have the blue light, set “What the lights show” to “Ready light; the instrument's own green / red (i1Pro 3)”. Then no blue light is sent, but the green and red signals after a strip are not shown either.
- **A wait after a light change shorter than 2.1 s has not been tried with ChromIQ on a real i1Pro 2.** A tester's i1Pro 2 lost about two readings in three when ChromIQ changed its light a few milliseconds before a reading. If the wait is too short, a reading can be lost, and you must read that strip again. A calibration is tried again by itself, and if it keeps failing, the measurement ends. Please tell us how many readings were lost if you try a shorter wait.
- **From 4.3.51, still true:** reading in rows, the dual scan on the table, a second page and the end of the arm's travel have still run only on a simulated table.
- The new and changed texts of this version are shown as proposed texts and may still be reworded.

## v4.3.51

**For everyone updating from 4.3.50: “Show the log file” in the Help window now sits directly left of Close, on the Help window's first page, and a timer of the app log can no longer write a measurement's summary before the Measure tab has finished with its files. For owners of an X-Rite i1iO 2 table who try the beta option “X-Rite i1iO support”: when a measurement starts and the arm is not at its resting place, what ChromIQ does now depends only on where the table reports the arm, not on which button you pressed. On some places it offers a homing that was recorded from there; over the rest of the measuring area and the front of the table it offers to try one, and says that it is a try. None of this has run on a real table yet: please read the known issues at the end. i1Profiler 3.8.7 and newer no longer work with the i1iO 2, so ChromIQ's pages no longer treat i1Profiler as the main way out. With the beta options off, ChromIQ measures as 4.3.50 did, and the charts it makes, your measurements and your profiles do not change.**

### New

Only with the beta option “X-Rite i1iO support” on:

- **ChromIQ offers to try bringing the arm home at START from over the measuring area and the front of the table.** Before, it moved nothing there or only after one of your answers. The page “The arm is not at its resting place” says plainly that this is a try: no recording shows the table's own homing starting from there when a measurement starts. If you press “Bring the arm home”, ChromIQ first asks you to take your hands away from the table and the arm. Please stay beside the table with its power switch in reach: switching the table off stops the arm at once. ChromIQ then reads the arm once more, sends the same homing it sends at the end of a measurement and checks that the arm arrived at its resting place. If it arrives, the next page says how to go on. If the arm does not move or does not arrive, ChromIQ sends nothing more to the table, and one page, “The arm did not get home”, says what you can do: press End measurement, switch the table off at its power switch, push the arm gently by hand to its resting place only if it moves easily, switch the table on and press START MEASUREMENT again. Only after that it names i1Profiler 3.8.6 or older. If you would rather not try, press End measurement: ChromIQ then moves nothing.

### Changed

Only with the beta option “X-Rite i1iO support” on:

- **One rule when the arm is not at its resting place at START.** In 4.3.50 the same arm at the same place was offered “Bring the arm home” or not, depending on whether you answered “The arm is out” or “Start”, and on whether a white calibration came first. Now the first reading of the arm decides, whichever step takes it. On a table that was already started and is not in its aiming mode:
  - The arm at its resting place: the measurement starts as before.
  - The arm out along the line straight in front of the resting place, up to about 8 cm out: ChromIQ offers the homing that i1Profiler was recorded sending from there when it started a table. This line is narrow: the arm must be no more than about 1 mm to either side of it.
  - The arm about 12 to 25 cm in front of the resting place, where i1Profiler's recorded homings at the end of a measurement started: ChromIQ offers the homing of 4.3.48, as before. The page now says only what those recordings show.
  - The arm anywhere else over the measuring area or in the front part of the table: ChromIQ offers to try, as described under New.
  - The arm anywhere else, for example beside that line close to the resting place, to the right of the measuring area where the alignment starts, or further towards you than any recorded aim: ChromIQ moves nothing and says why, with the same steps as the page “The arm did not get home”.
- **When ChromIQ sends nothing at START.** A table that is still in its aiming mode (“The table is still in its aiming mode”), a table that answers its first question in a way no recording shows, and a table that was just switched on while you tell ChromIQ that the arm is out (“The table has not been started”): ChromIQ sends nothing that could move the arm, and each page says what you can do. In the aiming mode: press End measurement, open i1Profiler 3.8.6 or older once while you stay beside the table with the power switch in reach, and press START MEASUREMENT again when the arm is at its resting place. After an answer no recording shows: press End measurement; with the arm at its resting place, switch the table off and on again and press START MEASUREMENT; with the arm out, the same as in the aiming mode. A table just switched on with the arm out: press Close, open i1Profiler 3.8.6 or older once, and press START MEASUREMENT again.
- **Pages that send you to i1Profiler now say that i1Profiler 3.8.7 and newer no longer work with the i1iO 2.** Only 3.8.6 or older can do what the page describes, so you may not have a version that can. Where ChromIQ cannot bring the arm home at a start, the page puts the table's power switch first and i1Profiler last. The page for a table that is not an i1iO 2 does not get this sentence, because there it may not be true.
- **The app log says what each START found and offered**: the table's state, where the arm was read, what ChromIQ offered or why not, and your answers.

For everyone:

- **“Show the log file” in the Help window now sits directly left of Close**, on the Help window's first page. On a help card it is no longer shown: press “← Back” to reach it. You also find the log file in Preferences, under Paths, at “Log file:”. When a help card cannot be printed, its message now says this too.

### Fixed

- **A timer of the end-of-measurement summary in the app log could not be stopped.** When the summary had been written, its 20-second fallback still ran, and when the next measurement had started meanwhile, it could write that measurement's summary before the Measure tab had finished with its files. On Windows this could bring back a short moment where two parts of ChromIQ open the same file. The timer is now stopped when the summary is written, and it goes with the measurement.
- **Buttons in the order the text explains them** (i1iO table beta): the page “The arm has not been this far forward on this table yet” shows first “Go forward carefully, my hands are away”, then “I will move the sheet”, also when the table's pages are shown in the Measure tab, as the pop-up windows already did. The page “The arm is not at its resting place” at START shows “Bring the arm home” first and End measurement second, in the Measure tab as in the pop-up.
- **The steps after a failed homing can be followed in their order** (i1iO table beta): the step that names i1Profiler now says to switch the table on first, because an earlier step switched it off.
- **A correction to the notes of 4.3.50**: they said that “Bring the arm home” after a stopped measurement had worked once on a real table. A tester reported this; there is no diagnostics file of that run.

### Known issues

- **None of the START cases with the arm out has run on a real table.** The homing from the line in front of the resting place is i1Profiler's, recorded once from 76 mm out; ChromIQ has sent it only to a simulated table. Keep the power switch in reach.
- **The try from over the measuring area and the front of the table has never been recorded at a start**, neither from i1Profiler nor from ChromIQ. The commands are the ones i1Profiler sends at the end of a measurement, where they are recorded. The only homing on record that ended with an error was sent to an arm left free for aiming, at the right end of the table; ChromIQ never offers the try to a free arm.
- **Whether the arm can be pushed by hand while the table is switched off is not known yet.** If it does not move easily, stop and do not force it.
- **Where ChromIQ still needs i1Profiler 3.8.6 or older, or the power switch.** i1Profiler 3.8.7 and newer no longer work with the i1iO 2, so you may not have a version that can help. ChromIQ still names it as the way to bring the arm home after a measurement that stopped in the middle with the arm out, when ChromIQ cannot bring it home itself; for a table that was just switched on with the arm out; and for a table that was left in its aiming mode. When a move may still be waiting, or the USB connection was lost, the power switch comes first; the table then comes back just switched on with the arm out, and ChromIQ does not start such a table. When ChromIQ cannot reach the table at all (no USB library, no driver, the wrong Windows version), the pages name measuring in i1Profiler 3.8.6 or older and IMPORT.
- **A table that was just switched on: ChromIQ cannot read the arm before it starts the table.** When you tell it the arm is out, it does not start the table, because such a start has never been recorded. When you tell it the arm is at its resting place while it is not, ChromIQ still sends the table's start-up, which then runs from where the arm is: no recording shows that. If the arm is not near its resting place after the start-up, ChromIQ stops and moves nothing more. So please put the arm at its resting place before you switch the table on, and look at the arm before you answer.
- **From 4.3.50, still true:** reading in rows, the dual scan on the table, a second page and the end of the arm's travel have still run only on a simulated table. The button “Show the log file” has not been checked on Windows when the name of the log's folder contains a space; if it does nothing there, you find the log file in Preferences, under Paths, at “Log file:”.
- The new and changed texts of this version are shown as proposed texts and may still be reworded.

## v4.3.50

**For everyone updating from 4.3.49: “Strip may be misaligned” now also finds a strip whose white paper at one end was read as a patch, a misread the check could not see before. It asks you, as it always has, and it never refuses a strip: Keep it keeps the reading in one click. For owners of an X-Rite i1iO 2 table who try the beta option “X-Rite i1iO support”: a real i1iO 2 has now read one complete page with ChromIQ 4.3.49, patch by patch, and this version changes what that first real page showed. The arm is brought home at the end of a measurement, the check at the third mark is gone, one plain question comes before the arm goes forward, and with the dual scan the table keeps M1 and M2 for every row that has them. Reading in rows, the dual scan on the table and a second page have still not run on a real table: please read the known issues at the end. With the beta options off, ChromIQ measures as 4.3.49 did, except that “Strip may be misaligned” asks about more misread strips, and the charts it makes, your measurements and your profiles do not change.**

### New

- **“Strip may be misaligned” also finds a strip whose white paper was read as a patch.** When you read a strip by hand, ArgyllCMS finds the patches in your one long movement by the change of colour from one patch to the next. When it takes the white paper in front of the first patch (or after the last patch) for a patch of its own, every reading after it is filed one place along, and the check could not see this when the first reading was a blend of paper and patch. Now ChromIQ also compares the first two or three readings of a strip, and the last two or three, with the colours one place along. When they fit those clearly better, it asks the same question as before, in words of its own (“The start of strip A was probably read one patch out of place”), with Re-measure this strip, Keep it and Stop. A first or last reading that looks like the white paper gets its own question (“The first reading of strip A looks like the white paper”), because one reading cannot tell a misread from a patch that did not print: look at the patch on the print, and choose Keep it if it is white or very pale. How often it finds a strip filed one place along: we moved the readings of real, correctly read strips on purpose, with the white paper read as patch 1. It found a shift of one patch at one end in about half of them (47 %), of two patches in about four of five (78 %), of three in 86 %, and a whole strip in 98 % (before: almost never for one patch, about half for two or three, the whole strip as before). With an i1Pro 2 it finds a little less (45 %, 70 %, 78 %, 95 %). On 1,497 real strips that were read correctly it asked nothing. The check is on by default. To switch it off, untick “Warn me if a strip looks misaligned” in Preferences ▸ Measurement: this switches off every question about misaligned strips.
- **The app log now tells what happened in a measurement, and keeps what is private out of it.** When something goes wrong, we will ask you for the app's log, and it now answers most of our questions by itself. At each start it names this version, your system, the build of ChromIQ's chart-reading helper and every beta option with its state. Each measurement writes what was in effect at its start (instrument, chart, patches, strips, patch size, filter, dual scan, checks), one line for each strip as it is decided (kept, asked about, read again, and why), every question a window asked with the button you pressed, the dual scan's and M0/M1/M2's start and end and where each file was written, and, with an i1iO table, each step of the sitting. The lines of the tabs' own logs are there too, in English. Before a line is written, a privacy filter replaces your home folder, your account name, your first and last name (also in device names such as “Annas AirPods” or “Anna's iPhone”) and your computer's name, and it replaces instrument serial numbers, device ids and Bluetooth addresses by short codes that stay the same on your computer but cannot be turned back into the number. Two lines that named your devices now say only what kind of device it was (the sound output at the start of a measurement) and how many paired Bluetooth ports were skipped. The log you already have is passed through the same filter once, at the first start of this version (with its older copies), and a line in the log says so; the crash log is cleaned at every start. What the filter does not remove: project, target and file names, printer names (unless the name contains your own), and anything you typed into a description or a note. Please look through the log before you send it if one of those is private. A name that is also an ordinary word (an account called “max” or “test”) is replaced only where it can only be a name, in a folder path or a device name. To find the file, press the new button “Show the log file” in the Help window: it shows chromiq.log in Finder or Explorer.
- **Every measurement file ChromIQ writes says which version wrote it.** The .ti3 of a measurement, its M0/M1/M2 files, a merge or an average, and now also a measurement from the i1iO table carry two lines in their header, CHROMIQ_VERSION and CHROMIQ_HELPER_BUILD. Your readings are not changed, and ArgyllCMS and older versions of ChromIQ read such a file as before.

Only with the beta option “X-Rite i1iO support” on:

- **The arm goes home at the end of a measurement.** After Save and stop or Discard and stop, ChromIQ now brings the arm to its resting place as part of the ending. The page “The arm now goes back to its resting place” asks you to take your hands away first, and the arm moves when you press “Bring the arm home, my hands are away”. When your sheet reached far towards you, ChromIQ first moves the arm a little back along the way it came. “Not now” moves nothing, and the way home stays offered while the table window is open. Please do not move the arm while you reach for the sheet: ChromIQ brings it home only from the place where it left it, and when the arm has been moved, it says so and moves it no more.
- **With the dual scan, the table keeps M1 and M2 for every row that has them.** A row whose second pass (with the UV light) failed keeps M0 only, and its own page says so (“Row 5 has M0 only for now”). Every other row keeps its M1 and M2, as when you measure by hand, and Continue Measurement with the dual scan also reads those patches again. In 4.3.49 the table kept M1 and M2 only when every patch had them.
- **Its own page when the table answers a small step towards the front with an error, or does not answer it** (“The table stopped during a small step towards the front”): what happened, that ChromIQ sends nothing more, where the arm was and was sent, and what to do, with the power switch first.

### Changed

Only with the beta option “X-Rite i1iO support” on:

- **No check at the third mark.** After your three aims, the arm no longer moves the measuring opening to the third mark to ask “Is the opening on mark 3?”. Nobody can see the opening under the instrument, and i1Profiler has no such step: its first row follows the aims directly, and ChromIQ's does too now. This was decided with the table owner who read the first real page, as a first answer that may still be revised. The checks of the three aims themselves stay. The slow steps towards the front now go only as far as the patches need, not to the mark (on the first real page, 9.5 mm less).
- **One plain question before the arm goes forward.** The front-zone page is now “The arm has not been this far forward on this table yet”: why ChromIQ asks, then two buttons, “Go forward carefully, my hands are away” and “I will move the sheet”, then what happens if the arm cannot go further. The second question before the slow steps is gone; the first button is the hands-off confirmation.
- **In row mode, the first row starts right after the aiming**, from the arm you have just aimed by hand, after its own hands-off question, as i1Profiler starts its first row.
- **The time limit for very small moves.** On the real table a move of a fraction of a millimetre was answered in 0.016 s. For a move only a little longer, 4.3.49's lower limit would have called such an answer too early and could have stopped a measurement for nothing. Moves of up to 1 mm now have no lower limit, and the time a longer move may take follows its straight-line length. Every one of the 1,102 real and recorded moves lies inside its window.
- **The question that starts the drive is asked again once** (“ChromIQ is about to drive your i1iO table”), because what has and has not run on a real table has changed.

With “Strip may be misaligned”:

- **The questions of the new check say one thing.** When a question can also mean a patch that did not print, it no longer also says that the strip should be read again. The questions name the buttons (“choose Keep it”) and the option that switches the check off.

### Fixed

- **4.3.49 left the table in its aiming mode when a measurement was saved with the arm out** (with “X-Rite i1iO support” on). ChromIQ switches that mode off only when it brings the arm home, so after Save with the arm left out over the table, the next START MEASUREMENT stopped, and its page named the wrong cause. Now the arm goes home as part of the ending, the last page says so if you leave it out, and the next START says “The table is still in its aiming mode” and what to do. If this happened to you with 4.3.49: press End measurement, stay beside the table with its power switch in reach, open i1Profiler 3.8.6 or older once and let it find the table (it should bring the arm home), then close i1Profiler and press START MEASUREMENT in ChromIQ again.
- **The page for an unknown answer of the table at START now begins with “Press End measurement”.** Until you press it, ChromIQ still holds the table's connection, and i1Profiler cannot find the table.
- **No page promises any more that i1Profiler brings the arm home from a place where no recording shows it doing that.** Those pages now say that it should, and to stay beside the table with the power switch in reach.

### Known issues

- **A real i1iO 2 table has read one complete page so far.** With ChromIQ 4.3.49 it read 528 patches patch by patch, on a Mac, with the aiming and the slow 5 mm steps towards the front, and “Bring the arm home” after a stopped measurement has worked once on a real table. The changes in this version come from that page and have run only on a simulated table.
- **Not yet run on a real table:** reading in rows (in this version the first row starts from the arm you have just aimed by hand: please keep your hands off the arm when you press Go), the dual scan on the table, a second page, bringing the arm home from the front of the table and the way back before it, and the end of the arm's travel towards you, which the slow 5 mm steps are meant to meet gently. Nobody has yet seen what a real table does at that moment; if the motor keeps working, switch the table off at its power switch. Keep the power switch in reach.
- **If you close the table window with the arm still out**, the table stays in its aiming mode, and ChromIQ cannot start a new measurement on it until the arm is home. ChromIQ cannot bring the arm home from a new measurement. i1Profiler 3.8.6 or older should bring it home, but no recording shows it doing that from the front of the table or from this mode: press End measurement in ChromIQ first, stay beside the table with the power switch in reach, and close i1Profiler before you press START MEASUREMENT again. ChromIQ does not start a table that was just switched on while the arm is out over the table, because that start has never been recorded.
- **The dual scan of the i1Pro 2 has been tried on a real instrument twice.** A tester made two real dual scans by hand: the pass with the lamp is sound, and M1 and M2 have not yet been checked against a reference. The other limits of 4.3.48 still hold (how close M1 and M2 come to X-Rite's values with the standard factor, the ruler by hand, both passes read again when one fails), and “High resolution spectral mode (-H)” and the dual scan still do not go together.
- **“Strip may be misaligned” cannot find every shifted strip, and it can ask about a correct one.** It does not find a moved strip whose first patch is itself white or nearly white, because that looks the same as a light print. On a print whose colours are far from the chart's design (for example one with green and blue swapped), it can ask about one strip per chart or more; each time, Keep it keeps the reading. A patch that did not print at either end of a strip is asked about every time.
- **“Show the log file” on Windows.** The new button “Show the log file” in the Help window has not been checked on Windows when the name of the log's folder contains a space. If it does nothing there, you find the log file in Preferences, under Paths, at “Log file:”.
- The new and changed texts of this version are shown as proposed texts and may still be reworded.

## v4.3.49

**For everyone updating from 4.3.48: this version is for the two beta options of 4.3.48. With the dual scan of the X-Rite i1Pro 2, and with the i1Pro 3 option that keeps M0, M1 and M2 from every scan, when measuring by hand ChromIQ no longer throws M1 and M2 away: the strips already read keep theirs when a strip is read with M0 only, and Continue Measurement now completes the strips that have M0 only. On the i1iO 2 table M1 and M2 are still kept only when every patch has them (see the known issues). By hand, the dual scan also guards its second pass better and asks for a new calibration once when the last one cannot give M1 and M2. For owners of an X-Rite i1iO 2 table who try the beta option “X-Rite i1iO support”, the table now drives as far forward as the points you aimed at, says plainly why it refuses three aims and what to do, and brings the arm back along its way before it sends it home from the front. These table changes come from the first real run of one table owner, and so far they have run only on a simulated table: please read the known issues at the end. With the beta options off, ChromIQ measures exactly as 4.3.48 did, and the charts it makes, your measurements and your profiles do not change.**

### New

Only with the beta option “X-Rite i1iO support” on:

- **The table goes as far forward as the points you aimed at.** Until now ChromIQ refused three aims when a mark lay further towards the front than any aim in the recordings it is built from, even when you had aimed at the right marks. Now the part of the table ChromIQ uses follows what you aimed at: your aims show where the sheet lies, and every move still stays inside the area they span. Part of a sheet that lies further forward than the arm has gone before is approached with care: ChromIQ asks you first (“Part of this sheet lies further forward than usual”), tells you what can happen there (see the known issues), and if you go on, it feels its way forward in small steps of 5 mm, checking after each step that the arm arrived.
- **ChromIQ remembers how far forward this table's arm has gone.** On a table ChromIQ has already driven, the question and the small steps are skipped up to where the arm went before. What ChromIQ remembers is kept in its own settings on this computer, under a key made from the table's memory, so it never writes down the table's serial number. A remembered value that is not exactly as ChromIQ wrote it is ignored as a whole, and it never widens the area your aims span.

### Changed

With the beta option “X-Rite i1Pro 3 and i1Pro 2: keep M0, M1 and M2 from every scan (beta)” on (for the i1Pro 3, and with the dual scan for the i1Pro 2):

- **By hand, M1 and M2 are kept for every strip that has them.** In 4.3.48, one strip read without its other conditions (for example a dual-scan strip without its second pass, or a value typed in by hand) ended M1 and M2 for the rest of the measurement, and at the end of the sitting even the strips read with both passes lost theirs. Now only that strip has M0 only, every other strip keeps its M1 and M2, and a strip read again without them loses its old M1 and M2 together with its old reading, so M0, M1 and M2 of a strip always belong to the same reading. Build Profile offers M1 and M2 once every strip has them, and until then it names the strips that have M0 only.
- **By hand, Continue Measurement completes the strips that have M0 only.** Before you start, the line under the Measure log names them (“Dual scan: Continue Measurement also reads strips C, D again” with “Refine / resume existing measurement (-r)” ticked, or “Dual scan: M1 and M2 are missing from strips C, D” without it). Continue Measurement starts with a calibration, reads the strips not read yet with all conditions, and takes you to each strip that has M0 only, as the refinement guide does. A measurement averaged from several reads is not offered this, because Continue Measurement would replace its averaged readings; Build Profile says so and what gives M1 and M2. When the instrument known before the read cannot give the other conditions, the Measure tab says that instead of offering it.

With the dual scan of the i1Pro 2 on, by hand:

- **The second pass of a strip is guarded.** While ChromIQ waits for the second pass (with the UV light), a click on the preview or a key that would move to another strip or patch is held, not sent, and the Measure tab says why (“Strip C: read its second pass first”). A calibration you ask for then starts after the second pass. Stop and Esc still work as before. This also holds while the first pass of a dual strip is being read. In 4.3.48 such a click ended M1 and M2 for the rest of the measurement, without a word.
- **A calibration that cannot give M1 and M2 is asked for again, once.** When the last calibration cannot give M1 and M2 (for example when the instrument was lifted from its white tile during the reading with the UV light), the next strip is not kept, and a window says how to calibrate again (“Calibrate again to keep M1 and M2”). If you read again without calibrating, ChromIQ keeps that reading with M0 only, as before, so you are never stuck.
- **“High resolution spectral mode (-H)” is refused before START.** The dual scan works in the standard resolution only, because the i1Pro 2's factory values for M1 and M2 are given in 10 nm steps. In 4.3.48 the measurement started and was then read in M0 only; now ChromIQ says so before anything is measured, and how to measure M0 in high resolution instead. On the table it was already refused before START.

Only with the beta option “X-Rite i1iO support” on:

- **Three aims that do not fit are explained.** The page now says which check failed and by how much: a mark that lies beyond the part of the table ChromIQ can use (with how far to lay the sheet back or to the side), two marks whose distance does not match the sheet, a corner that is not square, aims that did not move from one mark to the next, or aims that fit the coloured corner patches beside the crosses instead of the crosses. **End measurement** is always on that page, and from the second refusal in a row it says what to do if the reason does not help. The aiming page now describes the printed cross you aim at, not the coloured patch beside it. The check of the distances between the marks allows 2 mm plus 0.4 % of the side, because a real table read its long side 0.4 to 0.5 % long.
- **A free arm is judged by where it is sent, not by where it stands.** A move starts from where ChromIQ has just read the arm and goes only to places inside the area your aims span, so a free arm left near the edge of the bed after the aiming no longer stops the measurement only because of where it stands. A homing refused for a free arm says how far to push it by hand first.
- **Bringing the arm home from the front goes back along the way first.** When the arm stands further towards the front than the area 4.3.48 sent it home from (after a row at the front of the sheet, or after it met the end of its travel), **Bring the arm home** first takes it back along the way it came, to places it has already reached in this measurement, checks that it arrived each time, and then sends it home from there. The page after the homing says that the arm is home.
- **An unknown answer of the table at START is explained.** When the table answers ChromIQ's first question about its state in a way the recordings do not show, ChromIQ still sends nothing that could move the arm, and the page now says what to do (see the known issues).
- **The page after the arm stopped short of the front of the sheet** has its own headline, “The arm stopped short of the front of this sheet”, says about how many millimetres were missing and how far to lay the sheet back, and offers **Bring the arm home**.

### Fixed

- **The windows for measuring an i1iO chart in i1Profiler no longer say that ChromIQ cannot drive the table yet** (with “X-Rite i1iO support” on). Since 4.3.45 it can. These windows appear only for an i1iO chart that ChromIQ does not drive the table with, for example one opened from another folder, and they now say so, how to make a chart ChromIQ drives the table with, and then the way with i1Profiler.
- **A dual-scan measurement whose Continue Measurement was refused keeps its dual-scan mark** in the measurement file, so ChromIQ still knows it as a dual-scan measurement without its side files.

### Known issues

- **No part of the dual scan has run on a real instrument or a real table yet.** It was built from USB recordings of X-Rite's i1Profiler and checked against them, with a simulated instrument and on a simulated table. The other limits of 4.3.48 still hold: how close M1 and M2 come to X-Rite's values with the standard factor, the position ruler that the dual scan needs by hand, and both passes of a strip read again when one fails.
- **Of the table drive inside the app, only the white calibration and the first aiming have run on a real table.** No chart has been read on a real table yet. The changes to the table in this version come from the first real run of one owner, and they have been checked on a simulated table only.
- **The table may meet the end of its travel.** The table Beta now drives the measuring head as far forward as the points you aimed at. The cross hairs sit about 3 cm in front of the measuring opening, so on a sheet laid far towards you the head may be asked to go further than the table can take it. Before that part, ChromIQ asks you first and tells you this. If you go on, it approaches that part of the table in small steps of 5 mm and stops at the first step that does not arrive, so the head can run gently into the end of its travel once, by at most 5 mm, at low speed. Nobody has yet seen what a real table does at that moment. Normally ChromIQ then offers to bring the arm home: it asks you to take your hands away, takes the arm back along the way it came to a place it has already reached in that measurement, and starts the homing from there. If the table answers with an error instead, ChromIQ sends nothing more and tells you what to do. If you hear the motor keep working, or anything looks wrong, switch the table off at its power switch. To avoid all this, lay the sheet a few centimetres further away from you than you would in i1Profiler. On a table ChromIQ has already driven, the question and the small steps are skipped up to where it went before.
- **The way back before the homing is ChromIQ's own careful order, not one recorded from i1Profiler.** Every line it sends is in a recorded form, but no recording shows what i1Profiler does with an arm that far forward, because no recorded chart reached that far.
- **An unknown state of the table at START.** A table can answer ChromIQ's first question about its state in a way the recordings do not show (one did after its arm had been moved by hand). ChromIQ then moves nothing and does not read where the arm is. Switch the table off at its power switch, wait a few seconds, switch it on again and press START MEASUREMENT: when the table then reports that it was just switched on, ChromIQ offers the start-up i1Profiler uses for that, which brings the arm to its resting place. If the table still answers this way, open i1Profiler 3.8.6 or older once and let it find the table, then quit it and start again in ChromIQ.
- **A strip read again without its second pass has M0 only until it is read again with both.** For example a strip on which the position ruler could not be used: every other strip keeps its M1 and M2, and Continue Measurement or a new reading with both passes gives that strip its M1 and M2 back.
- **On the i1iO 2 table, M1 and M2 are still all or none.** The dual scan on the table keeps M1 and M2 only when every patch has them, as in 4.3.48, and otherwise keeps none; the new keeping of M1 and M2 per strip holds when you measure by hand.
- **“High resolution spectral mode (-H)” and the dual scan do not go together.** ChromIQ refuses the combination before START; for M0 in high resolution, switch the dual scan off.
- The new texts are shown in this version as proposed texts and may still be reworded.

## v4.3.48

**For everyone updating from 4.3.47: this version brings one new beta option, the dual scan for the X-Rite i1Pro 2. An i1Pro 2 has a small UV light beside its lamp. With the dual scan on, ChromIQ reads every strip twice, once with the lamp and once with the UV light, and from the two readings it works out M1 and M2 besides the usual M0, by hand and on the X-Rite i1iO 2 table. You do not need a licence for X-Rite's software for this. It is a first try: no part of it has run on a real instrument or a real table yet, so please read the known issues at the end before you rely on it. For owners of an i1iO 2 table who try the beta option “X-Rite i1iO support”, this version also brings the arm home without i1Profiler in the cases the recordings show (after certain stops, and at a START with the arm still out), moves the arm once more to a patch it stopped a little beside, and fixes a fault of 4.3.47: in a small window, a page that waited for your answer could show its answer buttons only after you scrolled. With both beta options off, ChromIQ measures exactly as 4.3.47 did, and the charts it makes, your measurements and your profiles do not change.**

### New

- **M0, M1 and M2 from an X-Rite i1Pro 2, by a dual scan (beta, a first try).** M0, M1 and M2 are three ways of measuring the same colour that differ only in how much ultraviolet light the paper gets. They matter for papers with optical brighteners, which glow blue under UV light: M0 is what the instrument's own lamp gives, M1 adds the amount of UV that daylight has, and M2 leaves the UV out altogether. Until now an i1Pro 2 gave ChromIQ M0 only. An i1Pro 2 also has a small UV light beside its lamp, and X-Rite's own software uses it to read each strip a second time. ChromIQ can now do the same: it reads every strip twice, first as usual with the lamp, then once more over the same strip with the UV light, and works out M1 and M2 from the two readings and the data X-Rite stored in your instrument at the factory. ChromIQ does this itself, so you do not need i1Profiler or a licence for any other X-Rite software. A step-by-step guide with pictures, for measuring by hand: [The dual scan, step by step](docs/i1pro2_dual_scan.md).
  - **Where to switch it on.** In **Preferences > Beta**, switch on **“X-Rite i1Pro 3 and i1Pro 2: keep M0, M1 and M2 from every scan (beta)”**, and then the switch under it, **“X-Rite i1Pro 2: also M1 and M2, by a dual scan (beta, first try)”**. A window first says what the option does and asks you to confirm it. The ⓘ beside the switch explains everything in more detail.
  - **Which condition your profile is made from.** In the Measure tab, “Spectral filter type (-F)” now chooses M0, M1 or M2 for your profile instead of being sent to the instrument (an i1Pro 2 accepts no filter choice). The measurement is saved in M0 as usual, with M1 and M2 beside it, in the same files the i1Pro 3 option uses. Once every strip has both passes, Build Profile starts at the condition you chose, and you can change it there.
  - **What you do by hand.** The calibration also reads the white tile with the UV light, which takes a few seconds more: keep the instrument on its tile until ChromIQ says you can lift it. Then read every strip twice on the ruler: the first pass as usual, and when the Measure tab asks for it, the second pass over the same strip, without lifting the instrument off the ruler. ChromIQ matches the two passes patch by patch with the instrument's position ruler and checks that the second pass really belongs to the same strip, so a second pass over the wrong strip is refused and read again.
  - **Which instrument.** The dual scan is only for the i1Pro 2. Before a measurement, ChromIQ tries to find out which instrument is connected without sending it anything: from the USB connection, or from what the instrument reported at the last measurement. When neither tells, a window asks you once, **“Which instrument do you measure with?”**, and explains how to tell the instruments apart. Your answer is remembered, and you can change it or let ChromIQ ask again under **“Instrument for the dual scan:”** in Preferences > Beta. At the start of every measurement the instrument reports itself, and that report always wins: if it is not what ChromIQ assumed, the measurement starts again the right way before anything is read. An i1Pro 3 and every other instrument measure exactly as without the option. An OEM i1Pro 2, such as an EFI ES-2000, may or may not have the UV light (ArgyllCMS names the part number EO2-XR-UF for the units built without it): choose “i1Pro 2” for it all the same, and ChromIQ notices by itself when it cannot make the dual scan; such an instrument then measures as always, without the dual scan.
  - **On the i1iO 2 table** (with the beta option “X-Rite i1iO support” on as well), the dual scan works patch by patch and in rows. Patch by patch, the i1Pro 2 reads every patch twice on the same spot, once with its lamp and once with its UV light, and the table moves exactly as in any measurement patch by patch. In rows, the arm drives along a row with the lamp, as i1Profiler does, and then straight back over the same row with the UV light. Patch by patch, when the arm stops a little beside a patch, it is moved there a second time before the patch is read (see Changed below), so both readings of a patch are always taken at the patch; in rows there is no such second move. Every reading of both passes is kept in the measurement's folder, so that the first real runs can be checked. ChromIQ checks that both passes lay over the patches where it expected them, and offers a row that does not fit again, as a row or patch by patch.

### Changed

Only with the beta option “X-Rite i1iO support” on:

- **ChromIQ brings the arm home itself where the recordings allow it.** After a stop at which ChromIQ found the arm away from its resting place right before its own homing, with the motors holding it out over the bed and the table answering everything as recorded, the stopped page now offers "Bring the arm home". It asks you to take your hands away first, then sends the arm home the way i1Profiler ends a job, once, and says whether the arm arrived. It is offered only when ChromIQ found the arm out at the start, before anything moved, and only where i1Profiler's recorded homings started. After every other kind of stop, and wherever no recorded homing starts (for example at the place where the aiming begins), the old advice stays: open i1Profiler once, or use the table's power switch.
- **A START with the arm still out.** The question before ChromIQ connects has a third answer, "The arm is out". ChromIQ then connects, reads where the arm is and moves nothing by itself; when the motors hold the arm where ChromIQ's usual homing of 4.3.47 may start (over the measuring area, in the front zone beyond it, or on the way to the resting place), it offers that homing and then goes on as usual, otherwise it says plainly why it cannot. "Bring the arm home" is no longer offered for a held arm where the homing would then refuse.
- **A patch the arm stopped a little beside is moved to once more.** When the arm stops 0.6 to 1 mm beside a patch in a patch-by-patch row, ChromIQ now sends the same move once more from where it stands, as i1Profiler does on the same table, before it gives up on the row. Only a second miss fails the row, so dense pages no longer use up their two rows read again on ordinary scatter. The window says so while such a row is read, and the measurement's diagnostics file records every such second move and whether it reached the patch. This applies to every row read patch by patch, with or without the dual scan; a row read as a strip, or a dual row, has its own arrival rule and is not moved to a second time.

### Fixed

Only with the beta option “X-Rite i1iO support” on:

- **In a small window, every page of the table that waits for your answer now shows its answer buttons.** In a small main window (for example 900 x 930 pixels in German), the page for a row that could not be read showed its text and then empty space, and its answers appeared only when you scrolled to the middle, while the arm stood over the sheet and waited. Every page that waits for an answer now keeps its answers in view at the bottom of the panel, at every window size ChromIQ allows; a text longer than the room scrolls above them, and its scroll bar shows that there is more. This fault was also in 4.3.47.

### Known issues

- **No part of the dual scan has run on a real instrument or a real table yet.** It was built from USB recordings of X-Rite's i1Profiler, made with two i1Pro 2 instruments, one by hand and one on an i1iO 2 table, and it was checked against those recordings and on a simulated table. Everything ChromIQ sends to the instrument for it is in the forms seen in those recordings, and nothing is written into the instrument. The first real runs may still stop early, or be refused where they should not be. If that happens, ChromIQ says why, and the Measure log, the diagnostics file and a USB recording of the run help us most: please send them to us on GitHub.
- **How close M1 and M2 come to X-Rite's own values.** On the recorded readings, ChromIQ's M1 and M2 agree with i1Profiler's values to a few hundredths of a ΔE00 on average (about 0.05 to 0.08) when the instrument's own factor is known. That factor differs from instrument to instrument, and ChromIQ uses a standard factor for every i1Pro 2. With it, M2 was off by about 0.2 ΔE00 on average (up to about 0.5 on single patches) on strongly brightened paper for one of the two instruments, and by less for the other; M1 by less. Papers without optical brightener should not be affected, but that has not been measured yet.
- **By hand, the dual scan needs the position ruler.** Read both passes on the ruler, without lifting the instrument between them. Without the ruler, ChromIQ measures M0 only.
- **If one pass of a strip fails, both passes are read again.**
- **M1 and M2 cannot be taken up again with Continue Measurement once they have ended** for a measurement (for example when the ruler could not be used on a strip): Continue Measurement then reads the strips still missing as M0 only, and the Measure tab says so before you continue.
- **Not covered yet:** “High resolution spectral mode (-H)”, and i1Pro 2 units built without the UV light or without the factory data the dual scan needs. ChromIQ notices such an instrument by itself and measures as always, without the dual scan.
- **On the table**, both passes of a row are judged on where they lay over the chart. How often a real table makes ChromIQ refuse a row, and whether the dual rows' timing holds on a real table, only the first real runs can show; reading patch by patch is the slower and careful way. Apart from the changes above, the i1iO 2 table behaves as in 4.3.47: the table drive has still not read a chart on a real table.
- **Bringing the arm home without i1Profiler after a stop is offered only in the recorded cases.** ChromIQ offers it only where i1Profiler's recorded homings started, with the motors holding the arm. At a START with "The arm is out", it offers the usual homing of 4.3.47 instead, which may also start over parts of the measuring area or its front zone where no recorded homing of i1Profiler started; if you would rather not, press End measurement and let i1Profiler bring the arm home. It is NOT offered for a free arm at the place where the aiming starts (the stop the first real table run had): no recording shows the table's homing from there, so for that stop the advice is still to open i1Profiler once, or to use the table's power switch.
- **The automatic second move to a patch is not itself recorded.** i1Profiler's recordings show the same move sent again from 0 to 0.3 mm beside a patch; a second move from 0.6 to 1 mm beside one, as ChromIQ now sends it, does not appear in them. Physically it is an ordinary short move of the table.
- **Neither the homing after a stop nor the second move has run on a real table yet.** Both were checked against the recordings and on a simulated table only. The diagnostics file records each of them, so the first real runs will show how they behave.
- The new texts are shown in this version as proposed texts and may still be reworded.

## v4.3.47

**For everyone updating from 4.3.46: this version is mainly for owners of an X-Rite i1iO 2 table who try the beta option “X-Rite i1iO support”. The calibration fix of 4.3.46 worked on the first real table: the white calibration was made, and the arm drove to the place where the aiming starts. One step later the measurement stopped, because a rule of ours was too strict for a real arm, which settles a little when the table lets it go. That is corrected, and the page after such a stop now has a button and says what to do. Everything after that point (aiming at the three marks and reading the rows) has still run only against a simulated table, so please read the honest limits below. For everyone, this version also fixes a few smaller things: the scan arrow in a small Measure tab, the files a chart keeps when you open it with no project open, the tooltip of “Open Chart File (.ti2)”, the ruler check (beta) on some i1Pro 2 instruments, and the film recorder guide. The charts ChromIQ makes, your measurements and your profiles do not change.**

### Fixed

- **The scan arrow on the Measure tab sits on its strip at every preview size.** At a small preview the arrow leaned a quarter of a strip towards the next one, because the two extra pixels that make it a little wider than the strip all went to its right side. It is now centred on the strip.
- **A chart opened with no project open keeps all the files that belong to it.** Opening a chart file from elsewhere while no project is open makes a new project for it, and that route copied only two of the files beside the chart, while the import into an open project copied all of them. So an i1iO chart lost the file the table is driven by, and an i1iSis or FD-9 chart its own file too. Both routes now copy the same files, and a chart that arrives without its printable pages gets them drawn from the chart itself, as the import into an open project already did.
- **The tooltip of “Open Chart File (.ti2)” no longer says that every chart is one ChromIQ made for you.** The button opens any chart file, also one made by ArgyllCMS or another program. The tooltip now says what a chart file is, that it can come from ChromIQ or from elsewhere, and that a chart file from outside your projects is copied into a project after ChromIQ asks you.
- **Ruler check beta, i1Pro 2 and ES-2000: a strip no longer loses its ruler figures because of one extra USB packet.** The check that the ruler data belongs to the readings of a strip expected the length i1Profiler's recordings had shown, with a margin of 64 samples. ChromIQ's own reading engine delivers 3 samples more than that, so when the instrument sent one extra packet of 64 samples at the end, the strip came out 67 off and was only checked the usual way (seen on a tester's ES-2000, issue 216). The check now uses the length ChromIQ's engine really delivers (measured on 183 of 184 strips of two instruments) and accepts a difference of less than half a reading, which still refuses ruler data that belongs to one reading more or fewer.

Only with the beta option “X-Rite i1iO support” on:

- **A table measurement no longer stops when the table lets the arm go for the aiming.** On the first real run of 4.3.46, the white calibration worked, the arm drove to the place where the aiming starts, and the table let go of it as it should. The free arm then rested about 1 mm from where the motors had left it, with nobody touching it, and ChromIQ stopped the measurement, because it allowed a free arm only half a millimetre there. That rule was ours and too strict: it was written for an arm the motors hold, and our simulated table never let its free arm move at all. A free arm may now settle by up to 5 mm there; if it moves further, ChromIQ still stops and sends nothing more to the table. ChromIQ asks the table nothing new for this: it reads where the arm is once, as before.
- **A stop that ends the measurement now shows what to do, with a button for it.** After such a stop the Measure tab showed a page without any button, said that ChromIQ had let go of the table while it still held its USB connection, and said that readings could be saved when nothing had been measured. The page now offers End measurement and says to press it before you open i1Profiler, which should then bring the arm home. If the arm is still free, the page says so first and asks you to leave it where it is, and it says whether there is anything to save.
- **The window for a chart the table cannot measure now says why, and what to do.** A chart that names the table but has lost ChromIQ's small file beside it (the chart's name with the ending “.i1io.json”, which holds where every patch and mark lies) still showed the old window saying that measuring with the table was being prepared for a later version, although ChromIQ can drive the table since 4.3.45. It now explains that this file is missing, how to make a chart the table can measure (Create Chart, “i1iO 2 + i1Pro 2”, “Load patch set” with the chart's own patch set), and how to measure the same patches by hand with the i1Pro 2 from the table's arm.
- **A row's last reading is saved even when the save after that reading had failed.** When the i1Pro 2's helper program could not replace its measurement file after a reading (on Windows this can happen while a virus scanner holds the file), ChromIQ took that message for a question the helper was waiting on, and if the row ended right then, it closed the helper without its final save. ChromIQ now treats only the helper's real questions that way (a failed reading, a communication problem, a failed calibration), so the final save happens. Nothing ChromIQ sends to the table changes.

### Changed

Only with the beta option “X-Rite i1iO support” on:

- **Before the arm moves after a question, ChromIQ looks again where it stands.** ChromIQ works out every move from where the arm was last read. Before 4.3.47, a move that came right after a question (for example the one asked before the arm first goes to a part of the table it has not been to yet) was worked out from a reading taken before that question, so an arm pushed by a hand while the question was open would have been driven from the wrong place. An independent safety review of this version found that. Now, if you answered a question or the table let the arm go since the last reading, ChromIQ reads the arm's position once more before it moves it. If a free arm moved by more than 0.2 mm in the meantime, or an arm the motors hold by more than 0.5 mm, nothing moves: the step stops, and Carry on reads again and checks the whole way from there. Otherwise the way is checked again from the new reading. The only thing ChromIQ sends the table for this is the same position question it already asks everywhere, which was recorded from i1Profiler.
- **An arm that stops a little beside its target makes the row fail instead of ending the measurement.** When a move ended normally but the arm was read twice between 0.6 and 1 mm beside the place it was sent to, ChromIQ ended the table part of the measurement. i1Profiler's own moves on a real table land up to 0.5 mm off, right at the edge of what ChromIQ accepts, so this could happen on any page. Now such a row fails cleanly: nothing is read there, and the question for a failed row offers to read it again, to read it patch by patch, or to skip it. At the check move, Carry on tries again. An arm more than 1 mm beside its target still stops everything as before, and ChromIQ never reads a patch from more than 0.5 mm beside it.

### Documentation

- **Film recorder guide: how a chart can use the whole frame.** The guide said that no setting lets a SpectroScan chart use the space at the top of the frame. That was wrong: with “Prioritise chart area, then fit patches to it” the margins you type are exactly the patch area, and the 35 mm frame holds 828 patches of about 1 mm instead of 576. The guide now explains where the band comes from with “Prioritise patch size, then fit to page” and gives the steps for the other way.

### Known issues

The honest limits of the i1iO table beta:

- **The table drive has still not read a chart on a real table.** On the first real run of 4.3.46, the start-up, the white calibration, the drive to the place where the aiming starts and the release of the arm worked on a real table. Everything after the release of the arm (aiming at the three marks, the white for strip rows, reading rows patch by patch or as strips, the instrument's button as Aimed) has so far run only against a simulated table, so a measurement on a real table may still stop further on. If it does, ChromIQ stops with a message, the page says what to do next, the table can always be switched off at its power switch, and the diagnostics file of the session tells us where it stopped: please send it to us on GitHub. You can still measure in i1Profiler and bring the measurement back with IMPORT.
- **The simulated table now behaves more like the real one.** It lets a freed arm settle as the real one did, lands its moves up to half a millimetre off as i1Profiler's recorded moves on a real table did, and lets the arm relax a little when it rests after going home. On it, the densest page (990 patches) is now read to the end, with about two rows read again; under the rules of 4.3.46 that page ended the measurement. How still a free arm stays while a question is open, and how often a real move lands more than 0.5 mm off, only a real table can show.
- **What ChromIQ sends to the table changed only by the one position question above.** In all 1,433 simulated test sessions, the lines ChromIQ sends were compared with those of 4.3.46: apart from that question before a move, they are the same, byte for byte.
- **If ChromIQ does not accept your three aims, you can aim again at once.** The check of the three aims has not yet run on a real table with a chart from ChromIQ.
- **Unchanged from 4.3.46:** the Windows driver help and Windows for ARM have not yet been tried with a real table. The new texts are shown in this version as proposed texts and may still be reworded.

## v4.3.46

**For everyone updating from 4.3.45: this version is for owners of an X-Rite i1iO 2 table who try the beta option “X-Rite i1iO support”. When 4.3.45 drove a real table itself, every measurement stopped at the white calibration at its start. That was a fault of ours, and it is fixed. On Windows, ChromIQ now offers to install the driver the table needs, the same way as for your measuring instruments, and the ARM64 version of ChromIQ can drive the table on Windows for ARM computers. With the beta option off, which is the default, nothing changes: your charts, measurements and profiles are made exactly as with 4.3.45.**

### Fixed

Only with the beta option “X-Rite i1iO support” on:

- **A table measurement no longer stops at the white calibration.** On a real i1iO 2 with an i1Pro 2, every measurement that 4.3.45 drove itself ended at the calibration at its start with the message that the calibration was not confirmed, although the i1Pro 2 had calibrated. The fault was ours: the i1Pro 2 is read through a small helper program that comes with ChromIQ, and that program reports the calibration at the start of a reading with a different message than a calibration you ask for later. ChromIQ waited only for the second kind, so it never heard that the white was made. Our simulated table, on which the drive was tried, sent the message ChromIQ expected, so no test noticed. ChromIQ now understands the helper's real message, and the drive is now also tested against the real helper program, with a stand-in for the i1Pro 2 that is built into it, not only against a simulated helper.
- **Ending a reading no longer makes ChromIQ force the helper program to quit.** When ChromIQ ended a reading early (the calibration step, a row that did not finish, or a failed reading), the helper program asked one more question that ChromIQ did not answer, so ChromIQ had to force it to quit after 5 to 25 seconds, with the i1Pro 2 still open. ChromIQ now answers that question, and the helper closes the instrument and ends at once.
- **A patch is read again after a failed reading.** When a reading of a patch failed, ChromIQ's second try of that patch always ended after 5 seconds with the message that the arm did not go to the patch, because the helper program was waiting for a different answer. Now the second try reads the patch again.
- **No white calibration on a patch in the middle of a row.** If the i1Pro 2 asked for a new white calibration in the middle of a row, ChromIQ's answer made it calibrate on the patch under the arm. Now no white is made there: that row's reading ends cleanly, and the readings already made in the row are kept, because the helper saves them after every reading.

### Changed

Only with the beta option “X-Rite i1iO support” on, and only on Windows:

- **ChromIQ now helps you install the driver for the i1iO table, the same way as for your measuring instruments.** On Windows, ChromIQ reaches the table through libusb-win32, the same driver ArgyllCMS reads X-Rite instruments through. 4.3.45 did not offer to install it for the table, because while the table has this driver, i1Profiler cannot use the table. That is true of every X-Rite instrument that has this driver, so the table is now treated like one. In Preferences › General, under “ArgyllCMS Binaries”, “Instrument drivers…” shows the table in a section of its own, “The i1iO table (beta)”, with its driver state and its own button, “Install Driver for the Table”. The table is always a choice of its own: that button installs the driver for the table alone, and the instruments' “Install Driver” never takes the table along, so you can give the i1Pro 2 in the table's arm (a USB device of its own, listed among your instruments) the driver while the table keeps X-Rite's, or the other way round. Installing works exactly as for an instrument: the window says what the installation changes on your computer, and Windows asks for your permission first. The table's section also says that while the table has this driver, i1Profiler cannot use the table, and how to give it back: the way ArgyllCMS's own installation guide describes for instruments, in Windows' Device Manager (right-click the device, “Update Driver Software...”, “let me pick from a list of device drivers on my computer”, X-Rite's driver from the list). ChromIQ has not yet tried those steps with a table, and the window says so. Nothing is installed unless you press the button and say yes to Windows.
- **START MEASUREMENT offers the driver instead of only refusing.** When you press START MEASUREMENT on a chart for the i1iO 2 and the table does not have the driver yet, the message now explains what is needed and offers “Install the driver for the table now”, which opens the same Instrument drivers window, or “Not now”, which installs nothing. The same happens when the i1Pro 2 in the table's arm does not have the driver (“Install the driver for the i1Pro 2 now”). This is checked before ChromIQ opens the table, so nothing is sent to the table either way. When the driver is installed, press START MEASUREMENT again. If Windows lists the table with the driver but its file (libusb0.dll) is missing, the message says exactly that and offers “Install the driver for the table again”, because the window will show the table as “driver installed” with its “Reinstall Driver for the Table” button.
- **Windows for ARM computers can now drive the table, with the ARM64 version of ChromIQ.** Many modern PCs have ARM processors (Snapdragon X laptops, for example). The ARM64 version (the download named ChromIQ-Windows-arm64) now finds the i1Pro 2 through Windows' own device list, which needs no extra USB library, and reaches the table through the same driver as on any other Windows PC. So on an ARM computer it lists the table in the Instrument drivers window and offers its driver at START exactly as on an Intel or AMD PC. The version for Intel and AMD processors (x64) cannot drive the table when Windows runs it on an ARM computer, because it cannot load the driver's file there: it offers no driver installation for the table, and START says to use the ARM64 version on that computer instead. Measuring in i1Profiler 3.8.6 or older and IMPORT work everywhere, as before. On every Windows PC, ChromIQ now finds the i1Pro 2 through Windows' device list.
- **A USB hub is never taken for a second measuring instrument.** Some USB hubs and docks use a hub chip whose maker also makes measuring instruments (WCH's very common 1A86:8091 chip, for example). Windows' device list, which ChromIQ now reads, does not say which devices are hubs, so START MEASUREMENT could count such a hub as another measuring instrument and refuse to start on an ordinary PC. ChromIQ now asks Windows which of the devices are hubs and leaves them out, as it always did on macOS and Linux.
- **A table that is not plugged in is named as such.** When the table is not connected (or switched off), START MEASUREMENT now says that ChromIQ did not find the table, instead of offering a driver for a table the Instrument drivers window cannot show.
- **On a Windows for ARM computer, the x64 version says so first.** It now says to use the ARM64 version before it asks you to get the table ready, not after, and it says plainly that neither version has been tried with a table on an ARM computer yet.
- **The way back to i1Profiler mentions the step Windows 10 and 11 may add.** If Windows asks how to search for drivers before it offers the list, choose “Browse my computer for drivers” first. That step is not in ArgyllCMS's guide and has not been checked on a real Windows yet.
- With the beta option off, which is the default, the Instrument drivers window is exactly as before and never lists the table. macOS and Linux are unchanged.

### Honest limits
- **The table drive has still not read a chart on a real table.** The fix for the calibration was checked with ChromIQ's real helper program and its built-in stand-in for the i1Pro 2 (no real instrument), with the table simulated, but not yet on a real table. Everything after the calibration (aiming at the marks, the white for strip rows, reading rows patch by patch or as strips, the instrument's button as Aimed) has so far run only against a simulated table, so a measurement on a real table may still stop further on. If it does, ChromIQ stops with a message, the table can always be switched off at its power switch, and the diagnostics file of the session tells us where it stopped: please send it to us on GitHub. You can still measure in i1Profiler and bring the measurement back with IMPORT.
- **The Windows driver help and Windows for ARM have not yet been tried with a real table.** The new offer was tried on a Mac in real windows, with ChromIQ made to take its Windows paths and with a simulated table: the Instrument drivers window with the table and the i1Pro 2 as separate choices (in English and German), the Windows for ARM sentence, the window with the beta option off, and START offering the driver for the table, for the i1Pro 2 and for a driver whose file is missing. With the beta option off, the window was compared call for call and word for word with 4.3.45: identical. **On Windows for ARM it was tried in a Windows 11 virtual machine without a table or an i1Pro 2:** the driver's file loads in the ARM64 version and the device list works, but no USB transfer to a table and no real measurement has run on an ARM computer yet. The installation itself was never run for the table: no table was available, and in every test the step where Windows takes over was replaced. A run of this version's Windows build in a Windows 11 virtual machine is still owed. The texts are shown in this version as proposed texts and may still be reworded.

## v4.3.45

**For everyone updating from 4.3.44: a new {patchsize} placeholder that prints the size of the patches on your chart, a clear explanation when your instrument does not accept the spectral filter you chose, and, on Windows, a reminder to switch off the printer driver's colour management before the print dialog opens. Charts that do not use {patchsize} are made exactly as before, and your measurements and profiles do not change. And with the beta option “X-Rite i1iO support” on, ChromIQ can now drive an X-Rite i1iO 2 table with an i1Pro 2 by itself, without i1Profiler: a first version that has so far run only against a simulated table, so please read its honest limits below. With that option off, which is the default, nothing about the table changes.**

### New
- **{patchsize}: the size of the chart's patches, printed on the chart.** Type {patchsize} in the Sheet text or in the clip border's text (it is in both Insert ▾ menus), or in the run's Chart Notes, and the chart shows the patch size in millimetres with one decimal each and no spaces, for example “7.0x7.4”: first the width across the strip, then the length along the strip, in the same order as the two “Patch size (mm)” fields. It is the size the chart was laid out with: the two numbers you typed, or the size ChromIQ worked out for you when the fields are on “auto”. So 7.0 x 7.4 typed prints “7.0x7.4” at any resolution, and the Preview line under the Sheet text shows the same number the chart will print for the sizes you typed, for hexagons too. Where ChromIQ works the size out only when the chart is made (the fields on “auto”, or “Prioritise chart area” chosen), the Preview line shows the example “7.0x7.4”, the way it shows example values for the other placeholders. On paper every patch is made of whole pixels, so a single patch can be a fraction of a pixel wider or narrower than this size, and the “Patch size” row under “Chart layout information”, which measures the first patch as drawn, can show a slightly different number. A hexagonal patch is measured from tip to tip. On a chart laid out by ArgyllCMS printtarg, {patchsize} in the Chart Notes is printtarg's own patch size. Where ChromIQ cannot know the size, {patchsize} prints nothing: on an FD-9 chart, and on a printtarg chart that is not RGB, has hexagonal patches or has only one strip on each of its pages. Thanks to jctay on the printerknowledge forum for asking for this.
- **Windows: a reminder to switch off the printer driver's colour management.** When a chart goes through the Windows print dialog, a window now opens first and says where the switch is: for Canon, Epson (by model) and HP printers in the words of the makers' own manuals, and what to look for on other makes. It also says what happens if the switch stays on: the driver changes the colours of every patch, a profile built from the chart is wrong, and a verification chart checks the driver's corrections instead of your profile. “Open the print dialog” goes on, “Cancel” prints nothing, and “Don't show this again” stops the reminder. When “Use default Windows printer dialog” is ticked in Preferences, it also tells you that a PostScript printer can get the chart directly, with no driver setting in the way. macOS and Linux are unchanged. Thanks to a tester on dpreview, whose chart lost about 30 % of its colour range because the driver's colour management was on.

### Changed
- **The Windows help on the Print Chart tab names the same menus as the new window.** Canon: on the “Main” tab set “Color/Intensity” to “Manual”, press “Set...”, and on the “Matching” tab set “Color Correction” to “None”. Epson, depending on the model: on the SureColor P700 and P900, “Mode” on the “Main” tab set to “Off (No Color Adjustment)”; on the SureColor T series, “Advanced Settings” on the “Printer Settings” tab, then “Color Mode” set to “Off (No Color Management)”. HP: the “Color” tab, “Application-Managed Colors”. The older help named menus such as “Color Options” and “Epson Color Controls”, which are not where these drivers switch their colour management off.

### Fixed
- **A spectral filter your instrument does not accept is now explained.** With “Spectral filter type (-F)” switched on in the Measure tab and set to a choice the connected instrument refuses, the measurement stopped at once and the tab went back to “Start Measurement” without a word. In ArgyllCMS 3.5.0 the i1Pro 2 (also sold as ES-2000) and the ColorMunki accept no filter choice at all, and the i1Pro 3 accepts the polarising filter only when a polariser is fitted. Now a window says what happened, which instruments this concerns and what to do: switch the option off (it is in Manual mode) and start the measurement again, and the instrument measures in its normal mode, which on an i1Pro 2 is M0. Nothing has been measured or changed when it opens. Thanks to a tester on dpreview for the report.
- **CR30: a project's own patch-by-patch setting is kept when you switch to it from a CR30 chart.** A CR30 chart is always read patch by patch, so ChromIQ holds “Patch-by-patch mode (-p)” for it and gives the box back when you leave it. When you switched from a CR30 chart to another project, ChromIQ could give back the value from before the CR30 chart instead of the one that project keeps, and the project's next save then stored that value in it. Now the project's own value is the one you see and the one that is saved.

### New (only with the beta option “X-Rite i1iO support (beta)” on)
- **ChromIQ drives the X-Rite i1iO 2 table itself.** With an i1Pro 2 clicked into the table's arm and a chart made for “i1iO 2 + i1Pro 2” in Create Chart, START MEASUREMENT in the Measure tab now moves the arm and reads the chart for you, in Guided and in Manual, without i1Profiler. Until now START only explained how to measure the chart in i1Profiler. That way still works: IMPORT in the Measure tab brings back a measurement made in i1Profiler 3.8.6 or older, as before. The drive is part of the existing beta option, so there is no new switch, and Preferences › Beta explains it in the option's (i). A chart made for another i1iO table keeps the i1Profiler steps.
- **The first time, ChromIQ explains everything before it moves anything.** On each computer, before the first drive, a window says what ChromIQ will do, that this is unofficial (X-Rite neither made nor approved it), what has and has not been tried on a real table, and how to stop the arm. You tick “I have read this.” and press “I understand, drive my table”; “Not now” sends nothing. ChromIQ remembers your answer and asks again only if that text changes.
- **How a table measurement goes.** ChromIQ first asks you to get ready: i1Profiler closed, the arm at its resting place over the small white tile, nothing on the bed but your sheet, and the arm's height set for your paper. You confirm two things before ChromIQ talks to the table at all. A table that has just been switched on can be started by ChromIQ, the way i1Profiler does, or you leave that to i1Profiler. The i1Pro 2 is calibrated on the table's white tile and stays in the arm, as i1Profiler does it; if you prefer its own white tile, choose that in Preferences › Beta or on the first page of a table measurement. ChromIQ makes the white only with the arm at its resting place over the tile, where every recorded calibration was made (if the arm stands a little off, it brings it home first, after asking you to take your hands away), and after a white on the instrument's own tile it reads the table's tile once to check that the white is right: if it is not, nothing is read with it and you calibrate again. You lay the page with mark 1 at the top left, the table lets go of the arm, and you push the arm gently by hand until the cross hairs of the sight sit on each of the three marks, pressing Aimed for each one. Instead of Aimed you can press the button on the i1Pro 2 itself, once, so your hand can stay on the arm; the button never starts a move. Before the arm moves after any question, ChromIQ asks you to take your hands away and waits until you confirm it, on a page of its own or with your answer to that question: the page you lay on the table, for example, is confirmed with “The page is laid, and my hands are away from the table”, and the arm moves only after that. The arm then goes to where ChromIQ works out the third mark is and asks whether the instrument's round opening sits on it; if not, nothing is read and the arm only goes home. Then the chart is read row by row, each row from the end with marks 1 and 2, as i1Profiler reads patch by patch, and a chart of several pages page by page, with the marks aimed again on each page.
- **Patch by patch by default, rows as strips as a first try.** “Patch-by-patch mode (-p)” decides how the table reads your chart. Ticked, which is the default for a table chart, the arm stops on every patch and the i1Pro 2 takes one reading there: the careful way, and the one we recommend. Not ticked, the arm drives along each row while the instrument reads all the time, the way i1Profiler reads a row, and ChromIQ finds each patch in those readings by where the arm was at the time: much faster, and a first try. ChromIQ never guesses a value: a row that cannot be cut cleanly into its patches is not kept, and you choose to read it again as a strip, read it patch by patch, skip it, or end the step. A row too long for one strip move is read patch by patch by itself. If strips work for you, keep that choice for every table chart: Save as Defaults on the Measure tab with a table chart loaded, Preferences › Beta ("Table charts start with “Patch-by-patch mode (-p)” ticked"), or the offer ChromIQ makes once after a measurement in which every row was read cleanly as a strip (its “Not now” stands where Close usually stands, so a quick click never changes your default). That is the table's own setting: charts for your other instruments keep theirs, and a project that keeps its own setting opens with its own.
- **Stop, Report a problem, and every ending.** Stop and Report a problem are on screen the whole time the table is in use. Stop halts before the next move, and nothing moves until you choose what happens next. Report a problem offers “Send nothing more”, or “Something looks or sounds wrong”, after which nothing moves except bringing the arm home, which ChromIQ asks about first; either way you can add a note in your own words. Whenever a move of the table may still be waiting, or a movement was not reported as finished, “Switch the table off now” at its power switch is the first thing ChromIQ shows, also when you press Report a problem at that moment, and no later window hides it; Stop and the line about the power switch stay on screen. ChromIQ says the arm is at its resting place only when the table has reported it there; otherwise it says where the table last reported it, and that i1Profiler brings it home when ChromIQ cannot. An answer after which the arm moves at once (Go, “The page is laid, and my hands are away from the table” and the others that say “my hands are away”) can be pressed only once its window has been on screen for a moment (0.6 seconds); until then it shows as not yet ready, in its own size, so the second click of a double click meant for the window before can never move the arm. The instrument's button waits the same moment before it counts as Aimed. When you end a measurement early, the arm stays where it is while you choose: Save and stop writes what you have read so far into the run, Discard and stop writes nothing, and Keep measuring goes on. Patches still missing can be read later: tick “Refine / resume existing measurement (-r)”, press START MEASUREMENT, and the table reads only those. A finished measurement ends in the usual completion window, exactly as when you measure by hand. During your first measurement ChromIQ also asks after each step whether the table and the arm did what you expected; at the end you can switch that question off, and on again in Preferences › Beta.
- **The first time in a panel, afterwards like your other instruments.** During your first table measurement, while ChromIQ asks after each step, the table's questions stand in a panel on the left of the Measure tab, with its own Stop. Once you have switched that question off (at the end of a measurement, or in Preferences › Beta), the Measure tab looks as it does when you measure by hand: its options greyed, the live-preview options still yours to change, the log telling you what the table does (where the arm is, which row and patch it reads, the white reference, each question and your answer), and the tab's own Stop, red while a table measurement is open, which stops the table before its next move and then asks whether to carry on, end the measurement or bring the arm home. Above it stays the line “To stop the arm at once, switch the table off at its power switch.”, and beside it Report a problem. Whenever the table needs an answer, a small window opens beside the chart, in the style of the measurement windows of your other instruments, and nothing moves while it is open; each one also offers End measurement. Unlike those windows, no button here is pressed by Enter, Return or the space bar: an answer that may let the arm move is always a click. Each window after whose answer the arm moves at once says itself how to stop the arm at its power switch, because it covers that line of the tab. You can move the window, and ChromIQ opens it there again next time, always fully on the screen it opens on. When ChromIQ is not the app in front, a window that opens makes ChromIQ's Dock icon bounce (on Windows its taskbar button flashes); it never takes the keyboard from the app you are typing in.
- **The table's own white values, used by default, as i1Profiler does.** The table keeps values for its white tile in its memory, and i1Profiler uses them when it calibrates on that tile. Table measurements in ChromIQ now do the same by default: on recorded readings of one real table, this made ChromIQ's code agree with i1Profiler's values to about 0.1 ΔE00 on average (about 0.65 ΔE00 with the instrument's own white reference). So a table measurement can differ slightly from a measurement you make by hand with the same instrument. To measure on the table with the instrument's own white reference, as by hand, switch off "Use the table's stored white tile values (as i1Profiler does)" in Preferences › Beta, under the table's other settings. ChromIQ reads the table's tile once after each calibration (the arm does not move). If at the first calibration the table's values cannot be read or do not look like those of a white tile, ChromIQ says so on screen and measures with the instrument's own reference. A measurement keeps the white reference it started with to the end, so that all its readings go into one file and it can always be saved: if a later calibration (after an hour, or when the i1Pro 2 asks for a new white) cannot use the table's values, ChromIQ does not use that calibration, reads nothing with it, and offers to calibrate again or to save what was read and end. The first page of a table measurement names the reference it uses, the session's diagnostics file records it, and a measurement file made with the table's values says so in its header (CHROMIQ_TABLE_WHITE). Readings made with and without the table's values never go into one file: a refinement, a resume, or the completion of earlier table readings that were made the other way is refused before anything is sent to the table, and the message says what you can do: switch the option in Preferences › Beta to the way those readings were made, or measure the chart again.
- **Every run type.** Profile runs, refinement runs (the table reads only the patches the refinement asks for), calibration runs and verification runs are all measured by the table and saved where a measurement by hand would be saved, under the same names. Readings from an earlier table measurement are only ever completed into a measurement of the same chart, and of the same verification.
- **A diagnostics file of every table measurement.** It records what was sent to the table, what came back, the times and the readings, and the versions of your system and of ChromIQ, but no serial numbers, no names and no folder paths. Whether it worked or not, please send it to us on GitHub: it is how this gets better for every table owner.
- **What the app now carries for this.** To talk to the table over USB, ChromIQ now includes pyusb 1.2.1 (BSD licence) and libusb 1.0.30 (GNU Lesser General Public License 2.1 or later), loaded as a separate, unmodified library; the details are in THIRD-PARTY-NOTICES.md. On Windows the table is reached through the libusb-win32 driver ChromIQ already uses for measuring instruments. This beta does not offer to install that driver for the table yet, because while the table has it, i1Profiler cannot use the table; a table without it gets a message that says so, and nothing is sent to it. On a Windows for ARM computer the drive works only where ChromIQ can load the USB library it needs; where it cannot, a message says so, and nothing is sent to the table. Measuring in i1Profiler and IMPORT work everywhere.

### Honest limits
- **The driver menu names come from the makers' manuals, not from every driver.** They were checked against Canon's IJ printer driver manuals, Epson's user's guides for the SureColor P700/P900 and the SureColor T series, and HP's support pages. Other models can name them a little differently, and a driver in another language shows them translated. The two new windows are shown in this version as proposed texts and may still be reworded.
- **Charts that do not use {patchsize} are unchanged, and this was checked.** Thirteen built-in presets of different kinds (i1Pro, i1Pro 3, ColorMunki, CR30 with hexagons, Scanner, Red River, one to six pages) were loaded and generated in the real app with 4.3.44 and with this version, once as they are and once with the layout stamp on and Chart Notes full of placeholders, and every file written was compared byte for byte (dates and the version number pinned): no difference.

### Honest limits of the i1iO table drive
- **What has run on a real table, and what has not.** On one real i1iO 2 with an i1Pro 2, on a Mac, with ChromIQ's separate tester program, these have run: the movements (the table's own homing, drives out over the empty table and back, and the mode in which the arm is pushed by hand), the start-up of a table that had just been switched on (once), the white calibration on the instrument's own tile and on the table's tile, and one reading of the table's tile. Reading rows, patch by patch or as strips, has not yet run on a real table with ChromIQ.
- **ChromIQ's own code gets i1Profiler's values from i1Profiler's readings.** The table's owner recorded i1Profiler reading two rows of 24 patches on his table, once as strips and once patch by patch, and sent the files i1Profiler saved. From the instrument's raw readings in those recordings, ChromIQ's own code worked out the 48 patch colours about 0.1 ΔE00 away from i1Profiler's values on average, when it uses the white values stored in the table, as i1Profiler does (about 0.65 ΔE00 with the instrument's own white reference). This is a computation on recorded readings, not a measurement made by ChromIQ on the table.
- **One wrong number was found and corrected.** Those runs showed that ChromIQ expected the arm in the wrong place after one short move at the start of the aiming. That would have stopped every measurement in the app right there, before any aiming. It is corrected in this version, with the place the real table reported twice. Three smaller things were corrected from the same recordings: one more answer of the table before a strip row is accepted, the speed i1Profiler scanned with is now one of the recorded speeds, and a position reading a hair outside the tolerance is read once more before ChromIQ stops.
- **The drive inside the app has so far run only against a simulated table.** Every screen, every movement, every ending and every run type was tried that way, on screen, with a simulated table and a simulated instrument that now behave like the real table did. Not one patch has yet been read by the app on a real table. The moves ChromIQ works out for your sheet (aiming, the rows, feeling its way towards the front of the table) are worked out the way i1Profiler's are, but they have not run on a real table yet, and so are reading rows as strips and using the instrument's button as Aimed (i1Profiler uses the button the same way). That is why ChromIQ asks you to look whether the opening sits on mark 3 before it reads anything.
- **Windows and Linux are completely untested.** It may not work there. If it does not, ChromIQ stops with a message that says what it found, and you can still measure in i1Profiler and use IMPORT. On Linux the table needs a small rule file before ChromIQ may open it; the message says so.
- **Only recorded commands are sent.** ChromIQ sends the table only commands taken from USB recordings of i1Profiler, never anything that writes into the memory of the table or of the instrument. Where the arm goes on your sheet is worked out by ChromIQ, at speeds that were recorded, inside the part of the table ChromIQ allows.
- **A chart without aiming crosses is aimed at its corner patches.** When the crosses are switched off in Create Chart, you aim the sight's cross hairs at the centre of three corner patches instead; the panel names each one as it is printed on your sheet (for example "patch A1, the one at the top left") and the preview rings it. A patch has no fine centre as a cross has, so aiming by eye is a little less exact there: the arm's move to the third point, and your look whether the opening sits on its centre before anything is read, is what catches an aim that was a little off.
- **How to stop the arm: switch the table off at its power switch.** That is always allowed, and ChromIQ will never ask you not to. Leave it off for ten seconds before you switch it on again. Unplugging the USB cable is not the same: it does not switch the table off. If ChromIQ ever ends while it drives the table (a crash, a forced quit, a power cut), switch the table off and on again before you open i1Profiler; ChromIQ's next START asks about that first.
- **Thank you, crismi2.** Everything in the table drive is built on the USB recordings of i1Profiler that crismi2 made on his own table, and on the tester sessions run there. Without that patience none of this would exist.

## v4.3.44

**For everyone updating from 4.3.43: the beta option “Custom page size in inches or pixels, and high resolution” gets one Units choice instead of three rows of size fields, and the run's Chart Notes can now use the same placeholders as the Sheet text, plus a new {logo}. With the beta option off, which is the default, charts are made as before, with two small visible changes: placeholders in your Chart Notes are filled in on the printed chart, and the ChromIQ logo on a chart now matches the logo in the app window.**

### New
- **Placeholders in “Run N Chart Notes”.** {page}, {date}, {seed}, {project} and the other placeholders of the Sheet text now work in the run's Chart Notes too. They are filled in only where the notes are printed down the edge of the chart, each page with its own page number; the notes are kept exactly as you typed them everywhere else (in the project, in the chart's files and in the reports). On a chart in fixed order {seed} is left out, as in the Sheet text. Notes without a placeholder are printed exactly as before. Anything in braces that is not one of these names, such as {date.year} or {abc}, is printed exactly as typed, in the Sheet text too. Thanks to jctay on the printerknowledge forum for asking for this.
- **{logo}: the ChromIQ logo in a line of text.** Type {logo} in the Sheet text (it is also in the Insert ▾ menu) or in the Chart Notes, and the chart shows the ChromIQ logo right there, as tall as the text and in its own colours, with “Chrom” in black and “IQ” in pink. It is drawn exactly as the logo at the top of the ChromIQ window (the same fonts, the same place for the “IQ” and the same colours), it takes no room from the patches and it needs no clip border, which makes it useful on a dense chart with no room for one. If the text is printed too small for the logo to be recognised, it is left out. Nothing changes on a chart that does not use it. Thanks to jctay on the printerknowledge forum for the idea.

### Changed
- **The ChromIQ logo printed on charts now matches the logo at the top of the ChromIQ window.** The letters are the same as before; the pink “IQ” now sits where the window's logo puts it, a little closer to “Chrom”. A chart made again with this version therefore differs from the old file in those few pixels of the logo and nowhere else: nothing about the patches, their positions, the other text on the sheet or any measurement changes.

### Changed (only with the beta option “Custom page size in inches or pixels, and high resolution” on)
- **One “Units” choice under Paper: Millimetres, Inches or Pixels (page size only).** The custom page size is now one pair of fields in the unit you choose, and the line under it says the page in the other units and in pixels. Inches also apply to every other length in the panel (margins, patch size, gaps and the rest) as a display: ChromIQ still keeps every length in millimetres, so typing 0.25 inches stores 6.35 mm and shows 0.25 again, also after reopening the project or loading a preset. The unit you see is the one a new resolution keeps: with pixels chosen the pixel count stays, with millimetres or inches the size on paper stays. Switching units only to look never changes your page. ChromIQ remembers your choice; it is your own preference and is not saved with a chart or a preset.
- **A chart whose page was typed in pixels opens with Pixels shown, and one typed in inches with Inches**, for that chart only, so a film recorder chart keeps its exact pixel count if you change the resolution afterwards. Your own choice is not changed by this.
- **Charts made with 4.3.43 open and generate exactly as before**, whatever unit you choose.

### Fixed (in the beta option)
- **A page typed in pixels that does not fit 1 to 2000 mm at the resolution set kept its pixels only while Pixels were shown.** Looking at it in millimetres or inches turned it into 2000 x 2000 mm for good. Now it stays exactly as typed in every unit, and the red line goes on saying why Generate waits.
- **A length typed in inches was rounded on the next load** (0.25 inch, 6.35 mm, came back as 6.3 mm after reopening the project or loading a preset), so the chart could change. It is now kept exactly.
- **Values ending in 25 loaded 0.1 mm differently with inches shown than with millimetres shown.** Both now round the same way.
- **Switching back to millimetres after typing one side in pixels gave the other side back with a pixel's rounding.** Each side you did not type comes back exactly.
- **The arrows in an inch field went up and down to a slightly different value, and the largest value shown could not be typed back.** Both now come back exactly.
- **The FD-9 there and back** takes the page and the resolution it was made for before anything is changed, so a page typed in pixels comes back as typed.

### Documentation
- **The guide for adding an instrument** (docs/adding_an_instrument.md, its checklist and its agent prompt) is updated: the two routes worked in parallel, devices that move, measurements brought back from another program, and the proofs we ask for.
- **The film recorder page** (docs/film_recorder_pages.md) now shows the Units choice.

### Honest limits
- **Still not tried with a real film recorder.** The pixel counts and the resolution written in the files have been checked on the computer, as for 4.3.43.
- **{logo} is drawn in the Sheet text and in the Chart Notes only.** Everywhere else, in the clip border's own text, in the notes on an i1iSis chart and in the Sheet text of an i1iO table chart, it is left out, never printed as the word; the other words of the notes on an i1iSis chart are printed as typed, as before. The logo is a picture, so in the optional PDF it is an image, not text.
- **A length typed in inches with the beta option on, opened while the option is off,** is shown and used in tenths of a millimetre again (6.35 mm becomes 6.3 mm), because the fields without the option have one decimal.
- **With the option off, nothing else changes, and this was checked again.** Every built-in preset was loaded and generated in the real app with 4.3.43 and with this version, the option off, and every file written was compared byte for byte (dates and the version number pinned), and the same with the option on and millimetres chosen: the only pixels that differ are those of the ChromIQ logo on the charts that carry it.

## v4.3.43

**For everyone updating from 4.3.42: a new beta option, “Custom page size in inches or pixels, and high resolution”, for charts that need an exact size, such as a chart imaged on film by a film recorder. With the beta option off, which is the default, ChromIQ makes, measures and builds exactly as before, and your charts, measurements and profiles do not change.**

### New
- **Beta: “Custom page size in inches or pixels, and high resolution” (Preferences > Beta, then restart ChromIQ).** Asked for by someone who images charts on a film recorder, which takes a picture of an exact number of pixels at an exact resolution (for example 4096 x 2730 pixels at 2731 pixels per inch) and reads the resolution from the file. With the option on, Create Chart > Manual offers:
  - **A custom page size in millimetres (now with fractions, such as 234.95), in inches, or as an exact number of pixels**, in three rows. The fields you type in are the ones that count, and the other two rows show the same size converted. A page typed in pixels comes out with exactly that many pixels on every page of the chart, whatever you do with the other fields. You can mix units, for example a width in pixels and a height in inches.
  - **A line under the paper size that says how many pixels the page will have**, for every paper size.
  - **A resolution of up to 6000 instead of 1200.** The resolution box takes what you type when you press Return or leave the box, so typing 2032 never sets 203 on the way.
  - **Output > “Resolution unit”**: the resolution can be written into the chart image in pixels per inch, as a whole number (a chart made at 2731 reads back as exactly 2731 pixels per inch), instead of pixels per centimetre, which stays the default.
  - **A size typed in pixels is kept exactly as you typed it, in any order with the resolution.** If at the resolution you have set a side would be longer than 2000 mm or shorter than 1 mm, the line under the fields says so in red and names the resolutions that fit, and Generate makes no chart until it fits. Nothing is shortened or changed for you.
  - **Save as Defaults, presets and the patch set editor keep the page as you typed it**, including a size with fractions of a millimetre, its pixels and the resolution unit. The patch set editor's top line names the page as it really is (for example “4096 x 2730 pixels at 2731 pixels per inch”).
- **An example for a 35 mm film frame, 4096 x 2730 pixels at 2731 pixels per inch** (about 38.1 x 25.4 mm), that gives a chart with no warning: Instrument SpectroScan, Paper “Custom…”, resolution 2731, 4096 x 2730 in the pixel row, Resolution unit “Pixels per inch”, patch size first with 1 x 1 mm patches, all four margins 1 mm with the instrument margins off, strip letters and row numbers off, no clip border content, no spacers, no stamp, Compression “None”. That is 576 patches (36 strips of 16) on one frame; with 2 x 2 mm patches it is 144. (Corrected after the release: the first text said 756 and 180, which cannot be reached with the settings the app offers, because the SpectroScan layout keeps about 8 mm free above the first row.)

### Changed (only for charts made with the new beta option)
- **A chart made with the beta option and opened while it is off** stays exactly as it is. Create Chart shows the nearest values its fields can show and says, in a note, what the chart's real page and resolution are. A chart whose size has only fractions of a millimetre is still generated at its own size. A chart with a size in inches or pixels, a resolution above 1200 or the resolution in pixels per inch is not generated again until you switch the option back on (Create Chart says so), so that no chart is made at another size by mistake.

### Honest limits
- **Not yet tried with a real film recorder.** The files have been checked on the computer: the pixel count on every page, the resolution written in the file (2731 pixels per inch reads back as exactly 2731), and the sizes of 8-bit and 16-bit, RGB and CMYK charts. If you image a chart made with this option, we would very much like to hear how it came out.
- **There is a memory limit for what only this option allows.** Drawing a very large page needs a lot of memory, so ChromIQ works out beforehand what a chart would need, and refuses one that would need more than about 8 GB, before it draws anything, with the page's pixel count and what to reduce. That is about 570 megapixels for a one-page 8-bit RGB chart and about 98 megapixels for a one-page CMYK chart (less with more pages or inks). The largest frame we were asked about, 18796 x 15748 pixels (296 megapixels), is made in RGB; the same page in CMYK is refused, and so is A2 at 6000 pixels per inch. The limit is the same on every computer. It applies only to a chart that uses what only this option allows: every chart ChromIQ 4.3.42 could make is made as before, however large.
- **Where it is offered.** Only in Create Chart > Manual, and only where the ChromIQ layout engine lays the chart out: for the i1Pro, i1Pro 3, ColorMunki and SpectroScan with “Use the ChromIQ layout engine instead of printtarg” ticked, and always for the CR30, the FD-9 and, with their beta options on, the i1iO and i1iSis. For the FD-9 the Resolution unit is greyed on “Pixels per centimetre”, because its layout always writes that; its page size and pixel count are as you set them. For the i1iO a custom page is turned upright, and a size typed in pixels turns with it and stays exact.
- **Reading a frame by coordinates is not built yet.** A chart for a reader that measures by position (such as Spectro32, with a mark for the first patch and the numbers it asks for) is a separate step and still being discussed. The example above leaves labels off so the grid is clean.
- **With the option off, nothing changes, and this was checked.** Every built-in preset was loaded and generated in the real app with 4.3.42 and with this version, the option off, and every file written was compared byte for byte (dates and the version number pinned): no difference. The same again with the option on and nothing new used: no difference. Earlier in this version's checks the same comparison also covered Guided mode, CMYK and six-ink charts, the stamp, the patch set editor, the i1iO, i1iSis and FD-9 charts, and old projects opened and generated again, with no difference either. The helper that talks to the measuring instruments is unchanged.

## v4.3.42

**For everyone updating from 4.3.41: a new beta option for the X-Rite i1Pro 2, which keeps a strip that ArgyllCMS refused only because of the white paper margin; with the i1iO beta option, i1iO charts of several pages can now be measured in i1Profiler one sheet at a time and brought back; and small fixes to the ruler check, the M0, M1 and M2 option, the chart's printed text and the patch set editor. With the beta options off, which is the default, ChromIQ measures, builds and checks exactly as before, and your charts, measurements and profiles do not change.**

### New
- **Beta: “X-Rite i1Pro 2: keep a strip refused only because of the paper margin” (Preferences > Beta).** When you read a strip by hand, ArgyllCMS sometimes refuses one that was read perfectly well: the white paper margin at one end was long enough to count as a patch of its own (“Too many patches”), or the reading began on the first patch with no white paper before it (often “Not enough patches”). With this option on, ChromIQ takes a second look at exactly those strips. It keeps one only when the colours of the whole strip clearly match the strip it should be (at least twice as well as any other strip, a shifted position or the other direction), each half on its own is in place, what is left out at the ends is the paper, and the ruler shows that the instrument moved forwards over each kept patch about one patch length. A kept strip then goes through every check an ordinary strip goes through, its values are worked out exactly as ArgyllCMS works out any patch, and the Measure log says so in one line. A strip ArgyllCMS accepts today never changes. It needs the ruler check (beta) and works only with an i1Pro 2 that reports its ruler.
- **The ruler diagnostics file opens with a summary of the margin tolerance's decisions**: how many strips it kept and refused, the refusals grouped by reason, and for every kept strip the numbers the rule used (how the ruler travel was accounted for, how much better the strip fitted than the best alternative). The file stays compatible.
- **i1iO charts of several pages, measured in i1Profiler one sheet at a time (beta, with “X-Rite i1iO support” on).** Until now only a one-page i1iO chart could be brought back from i1Profiler's “Measure Chart”. Now the Start window of a chart of several pages lists every sheet with its columns, rows and corner patches; you measure each sheet on the table with “Measure Chart”, save each as a .cmxf file and import them on the Measure tab, one at a time, in any order, or several at once. ChromIQ works out from the grid and the colours which page each file is, puts every reading on its own patch, refuses a file of another chart or a sheet that lay turned round (and says which page and how to lay it), and asks you when two pages look too much alike to tell. You can close ChromIQ in between: the pages already imported stay in the run. The run's measurement is written only when every page is in, and until then Build Profile says which pages are still missing and builds nothing, also when it is still showing a measurement from another project you worked on before.

### Changed
- **Ruler check (beta): after a turn, the next strips are compared at once.** When the ruler sees a strip the other way round and the strip's own colours confirm the order it was saved in, the check now starts again from that strip's way round. In 4.3.40 and 4.3.41 it waited until enough strips agreed: on a tester's session, four strips in a row after each quick turn back were not compared at all. Replayed on that session's ruler records, with colours that confirm the order as his did where they were looked at, none is left out now. Right after such a turn a strip is also still held against the old way round, so a strip the check would have asked about before is still asked about. One strip turned on its own now gets a second calm note in the Measure log, on the strip after it. On charts whose strips look alike in both directions nothing changes.
- **Ruler check (beta): its help says that turning the sheet or the ruler round is fine**, and what the check does after a turn.
- **Beta “M0, M1 and M2”: the help says what has been compared.** ArgyllCMS's M0, M1 and M2 values for the i1Pro 3 have now been compared with X-Rite i1Profiler's on one i1Pro 3 and one paper, and they agreed within 0.15 to 0.19 ΔE00 on average. That is one instrument and one paper; other instruments and papers have not been compared yet.
- **Build Profile, “Build from”: the help names the measurement that does not record its condition**, which is offered only “As measured (condition not recorded)”.
- **Patch set editor: the line that says which chart is loaded is readable again.** At the window's normal size it was cut to nothing, and it named an i1iSis chart “-ii1”, the i1Pro's code. It now has a line of its own and names the instrument a loaded chart was laid out for (for example the i1iSis).
- **Patch set editor: “Ensure unique colours” and “Pure white & black” no longer contradict each other.** The help and the tooltip now say that the copies of pure white and black are the one exception: they stay identical on purpose, so their readings can be averaged.

- **Measure tab, “Spectral filter type (-F)”: each entry says what it is**, with the measurement condition first: “M0: no filter (lamp as it is)”, “M1: D50 daylight (with UV)”, “D65 daylight filter”, “M2: UV cut (no UV)”, “M3: polarising filter”, in your language. What ChromIQ sends to ArgyllCMS, the entry chosen when you switch the row on (M1) and your saved settings and presets are unchanged. The row's help now also says which instruments accept which entry: in ArgyllCMS 3.5.0 the i1Pro 3 accepts M0, M1 and M2 (M3 only with a polariser), the Spectrolino M0, the D65 filter, M2 and M3, and instruments without such modes or filters, such as the i1Pro 2 and the ColorMunki, none of them: the measurement then does not start.

### Fixed
- **A ChromIQ layout engine chart whose patch order is not randomised no longer prints a seed.** The seed only decides the order when randomising is on; on a chart in fixed order it decided nothing, so “seed …” is now left out of the sheet's text, of the layout stamp and of the Create Chart log there. In a chart note of your own, {seed} goes with the words that only name it (“seed:”, “(seed {seed})”) and with the separator or brackets around it, so nothing like “seed:” or “()” is left behind; a word written with “:”, “#” or “=” right before {seed} counts as its name and goes with it; any other text stays as you wrote it. Thanks to jctay on the printerknowledge forum for the report and the picture.
- **The line down the edge of a ChromIQ layout engine chart (“Chart layout … | ChromIQ layout engine | ChromIQ …”) is centred on the patches**, not on the paper. On a sheet with more paper above the patches than below it sat visibly off their middle. The patches themselves do not move.
- **The settings stamp down the right edge is no longer printed over white patches at the end of a page.** On a chart in fixed order the last strip of the last page can be filled up with white patches, and the stamp (“Stamp settings down the right edge”, off unless you tick it) took them for paper and printed over up to 17 of them, without a warning. It now always starts right of the patches. Where there is no room there, it is printed over the patches as before, with the red warning in the Create Chart panel and a line in the log.
- **Ruler check (beta): a strip saved back to front right after a one-strip turn is asked about again**, as in 4.3.41. After a turn the earlier way round is now kept as a second reference until the strips since the turn agree among themselves, not merely until three of them have been read.
- **Beta “M0, M1 and M2”: a temporary file left by a crash is cleared away.** If ChromIQ's chart-reading engine stopped while writing a condition file, its temporary copy stayed in the run's “conditions” folder. It is now removed with the other files nothing needs any more (only that kind of file, only in that folder, and only when it is older than 10 minutes).

### Honest limits
- **Margin tolerance: please do not lift the instrument off the ruler during a swipe.** If it is lifted and set down again further along, the ruler cannot see the stretch it was carried over, and in rare cases a strip kept by this option can then be wrong. Every decision the option makes is recorded in the ruler diagnostics file, and we would very much like to have that file.
- **The margin tolerance has not yet been used with a real instrument.** It was tested on the computer only: on wrong readings built on purpose from the expected colours of 28 real charts (none of them was kept, except the lifted instrument above), and on the recorded i1Pro 2 sessions of one tester, where it kept 10 of the 31 strips ArgyllCMS refused, each correctly.
- **i1iO charts of several pages: not yet tried with a real measurement of several sheets.** The import has been tried with one real measurement of a single sheet and with measurement files that ChromIQ's own tests make up. When ChromIQ asks which page a file is, please check the page number and the corner patches it shows: a wrong answer would put the sheet's readings on the other page.
- **On an i1iO chart whose patch order is not randomised, the last sheet can be refused even when it was measured correctly**, because it can end in patches that look alike. The Start window says so. If it happens, make the chart again with “Randomise patch order” ticked.
- **The ruler check is still a beta and has seen few real sessions.** If you use it, the diagnostics file it writes helps us most.

## v4.3.41

**For everyone updating from 4.3.40: a new beta option for the X-Rite i1Pro 3, which keeps the readings of all three standard measurement conditions (M0, M1 and M2) from one scan, so you can choose in Build Profile which one a profile is made from. With the option off, which is the default, ChromIQ measures, builds and checks exactly as before, and your charts, measurements and profiles do not change.**

### New
- **Beta: “X-Rite i1Pro 3: keep M0, M1 and M2 from every scan” (Preferences > Beta).** In one scan the i1Pro 3 lights the paper both with and without ultraviolet, and ArgyllCMS computes from that scan the readings under all three conditions, with the instrument's own calibration data: M0 (the instrument's own lamp, as most instruments have always measured), M1 (like daylight, with its ultraviolet, so optical brighteners glow) and M2 (ultraviolet cut out). Until now ChromIQ kept only the one chosen as “Spectral filter type” in the Measure tab. With this option on it keeps the other two as well, from the same scan, in the run's “conditions” folder. Your measurement itself stays exactly as before, and nothing extra is sent to the instrument.
- **Build Profile: “Build from”** appears with the option on and lets you choose the condition the profile is made from. A condition that is not there for this measurement is greyed out, and pointing at it tells you why. A profile built from M1 or M2 gets “-M1” or “-M2” at the end of its default description; a description you typed yourself is left as it is. “Build from” can be saved in a preset and with Save as Defaults.
- **Checks and verifications follow the profile.** Check & Refine checks a profile against the readings it was built from. A verification measurement keeps all three conditions too and is judged in the condition its run's profile was built from, and its report says which one. This also holds when the option is switched off later. When those readings are missing, the report and Check & Refine say so instead of quietly comparing two different conditions.
- **Averaging:** when reads are averaged, the same reads are averaged in all three conditions. A condition one of the reads does not have is not offered for the average, and Build Profile says which read lacks it.

### Changed
- **The help of “FWA Compensation (-f)” now says plainly that it is an estimate.** The option takes ordinary M0 readings and estimates how the paper looks under another light: with D50 the estimate is like M1, with D50M2 it is like M2. Nothing is measured under that light, and your measurement stays an M0 measurement. The help in Build Profile and in Check & Refine now says so, and says when the option helps and when it does little.

### Honest limits
- **Only the X-Rite i1Pro 3 can do this.** The i1Pro 2 would need a different method, which is not built. With another instrument the option simply does nothing.
- **The M1 and M2 values come from ArgyllCMS's computation and have not yet been compared with X-Rite i1Profiler's on a real instrument.** Please compare them with i1Profiler's before you rely on them, and if you can, send us both files: that would help a lot. (Since then M1 has been compared on one i1Pro 3 and one paper: see 4.3.42.)
- **Only strips or single patches read by hand keep all three conditions.** Calibration measurements, refinement builds (which merge an earlier measurement) and the polarising filter use only the condition chosen in the Measure tab, and so does a measurement that was started with the option off and continued with it on.

## v4.3.40

**For everyone updating from 4.3.39: a fix for the ruler check (beta), which asked about strips that were read correctly when the sheet or the ruler had been turned round, and two small fixes for i1iSis charts and the Measure tab. Your charts, measurements and profiles do not change.**

### Fixed
- **Ruler check (beta): a turned sheet or ruler no longer brings up a question when the strip's own colours confirm the order it was saved in.** The check puts two things side by side: which way the ruler saw the instrument move, and in which order the readings were saved. Together they show how the sheet lay, so turning the sheet or the ruler round looks the same to the ruler as a strip saved back to front. In 4.3.39 one turn meant a question about every strip after it. Now ChromIQ also compares the strip's colours with the chart, both ways round. When they clearly match the order the strip was saved in, there is no window: the Measure log says in one line that the strip lay the other way round and that its readings were saved the right way round, and the following strips are compared with the new way round.
- **Ruler check (beta): a strip counts once, however often it is read.** Reading a strip again replaces what its earlier reading told the check, and a strip ChromIQ thinks was saved back to front does not count at all. Before, every reading counted, so a few readings of one strip could decide how the next strip was judged.
- **Ruler check (beta): the log says which way the instrument moved over the patches only when the ruler and the saved readings agree.** It is now its own line, written once the strip is saved. Before, it could say “against the reading direction” for a strip read from the first patch to the last after the sheet was turned.
- **i1iSis charts (beta): the row numbers keep a small gap (0.5 mm) to the dashed outline.** In 4.3.39 some layouts printed them on the line. Where they do not seem to fit with that gap, ChromIQ checks the chart's actual numbers before giving up; if they still do not fit they are left off, and the log and the “i1iSis chart (Beta)” group say so and what makes room.
- **Measure tab: no strip-scanning hint for charts measured in i1Profiler** (i1iSis and i1iO charts, with their beta option on), because ChromIQ does not read those sheets itself. The log no longer says that strip recognition is used for an i1iSis chart or for the CR30, which is set down on each patch by hand.

### Changed
- **Ruler check (beta): the window about the direction is rewritten.** It says what is compared, names a turned sheet or ruler as the likeliest harmless reason, then the case it guards against, then what each button does. When the strip's colours point to back to front, a separate window says so and does not call it harmless.
- **Ruler check (beta): “Continue Anyway” on the direction window tells the check how the sheet now lies**, so after a turn on a chart whose colours cannot tell, the questions stop after one or two strips. Closing the window with Escape keeps the reading, as before, but does not count as that answer.
- **Ruler check (beta): the diagnostics file records more about the direction** (what the colours said, which strips counted, and which answer a strip's count waited for). Its format stays compatible.

### Honest limits
- **On charts whose strips look alike in both directions (ramps, calibration charts), a turn is still asked about**, because the colours cannot confirm the order there. Answer “Continue Anyway” if you turned the sheet or the ruler.
- **Right after a turn, a few strips are not compared at all (one or two as a rule, up to four when the sheet is turned back again after only two strips)**, until enough of the strips read since then agree on the new way round. The Measure log says so in one line when that happens. (Since 4.3.42, when the strip's colours confirm the turn, the next strips are compared at once.)
- **If “Continue Anyway” is pressed on two such strips in a row while the sheet was not turned, the check pauses the direction question for a few strips** until enough strips agree again, and says so in the Measure log.
- **The ruler check is still a beta and has seen few real sessions.** If you use it, the diagnostics file it writes helps us most.

## v4.3.39

**For everyone updating from 4.3.38: fixes for measuring with the i1Pro family and the ColorMunki, and for the two X-Rite beta options. The most important fix: on a chart in fixed order (not randomised), ChromIQ's instrument reader could save a strip back to front because it looked a little more like another strip turned round, on every attempt. That is fixed. New are a “Turn this strip round” button, an explanation when a strip is refused twice as “Reading is inconsistent”, notes about patches that are too short or charts without spacers, and, behind the i1iO beta option, the import of a measurement made with i1Profiler's “Measure Chart”. Your charts, measurements and profiles do not change.**

### Fixed
- **A strip on a chart in fixed order is no longer saved back to front because it looks like another strip turned round.** When ChromIQ's instrument reader decided which way round to save a strip, it went by whichever row of the chart fitted best, even though it saved the strip under its own row. On a tester's chart, strip 9 read forwards looked slightly more like strip 13 read backwards, so strip 9 was saved back to front on every attempt, and “Re-measure this strip” only went round again. In 4.3.38 this could save a strip's readings under the wrong patches. Now a strip saved under its own row takes that row's own direction whenever that row shows its direction clearly. Randomised charts, strips that were read correctly and “Bidirectional disabled (-B)” work exactly as before.
  - **Worth knowing:** on a row whose colours are too like another row's to tell, a strip you swiped by mistake (another strip read while ChromIQ waited for this one) with warnings suppressed (-S, ChromIQ's default) is now saved in that row's own direction without a question. 4.3.38 sometimes asked “filed back to front?” about it by accident. “Was a strip read twice?” still catches it when the right strip is read.
- **i1iSis charts (beta): the notes band shows the chart's real numbers.** It printed a sample patch count (560) and counted the rows as strips. It now takes the patch count, the strips on the page and the patches per strip from the finished layout, in the same terms as the Create Chart panel.
- **i1iSis charts (beta): “Show row indicators” now prints the row numbers.** On the usual A4 chart there was 0.4 mm too little room, so they were left off. They are now set smaller before they are left off, and they sit inside the dashed outline. When there is still no room, the log and a note in the “i1iSis chart (Beta)” group say so, and what makes room.
- **i1iSis charts (beta): “Strip letters place” is greyed while “Show strip indicators” is off**, because it only chooses where the letters go. Its help says which box switches them on.
- **i1iSis charts (beta): the Guided summary says “i1iSis”**, not the internal code XRISIS.
- **i1iO charts (beta): the chart notes name the instrument “i1iO”**, not the internal code IO2.
- **Windows that ask where a chart or patch set should go no longer let their buttons overlap.** In German, “Lieber als neuen Lauf bauen” ran under “Nur das Chart ersetzen”. The buttons now stay side by side in one row when they fit, and otherwise sit side by side in as few rows as fit, so none overlaps and every button stays on screen, also on a small laptop.
- **The row and column check of the chart scan window now works on charts with numbered strips and lettered patches** (such as “12I”). It was skipped on them without a word.

### New
- **Import of an i1Profiler “Measure Chart” measurement for i1iO charts (beta, with “X-Rite i1iO support” on).** Measure a ChromIQ i1iO sheet with i1Profiler's “Measure Chart”, then use Import Measurement on the Measure tab. ChromIQ puts each reading on the patch at its place in i1Profiler's grid, and before it files anything it checks the grid, the number of readings and, from the colours, that the sheet lay the right way and that the three corner patches were aimed at correctly. A measurement that does not fit is refused with the reason and how to measure again. When you press Start on an i1iO chart, the Measure tab explains the i1Profiler steps.
  - **Its limits:** it rests on one real file from a tester, and it handles one page at a time. On very small or very uniform charts the colours cannot prove that the corners were aimed at correctly. On a chart of two strips or fewer (such as the two-strip verification chart) the measurement is filed and ChromIQ then says plainly, in the log and in its window, that it could not check the aim. On a chart whose colours cannot tell (ramps, colours in order, many nearly identical colours) ChromIQ asks you first, and after filing says the same. Either way it tells you how to be sure: measure again aiming carefully at the three corner patches, or compare a few patches by eye in the preview.
- **“Turn this strip round”** in the window that says a strip was probably saved back to front, when the strip did not also slip: ChromIQ turns that strip's readings round and saves them, only when you click it.
- **When the same strip is refused a second time with “Reading is inconsistent”**, ChromIQ explains what usually causes it (a very dark patch straight next to a very light one, or patches shorter than the instrument likes) and what helps.
- **A note when a chart's patches are shorter than ArgyllCMS's minimum for your instrument** (10 mm along the strip for the i1Pro family, 16 mm for the i1Pro 3 Plus, 14 mm for the ColorMunki), in Create Chart and once in the Measure log. Nothing is refused or greyed. The ColorMunki's Extra-high density mode gets its own words.
  - **Worth knowing: the default Guided chart for the i1Pro family on A4 (484 patches, 9.5 mm long) shows this note**, and so do other layouts ChromIQ sizes by itself (small papers, and A4 or Letter with about 420 patches or more, 8.1 to 9.5 mm). Those patches really are a little shorter than ArgyllCMS's 10 mm. When ChromIQ chose the size itself and the patches are longer than 8 mm, the note is a calm line in the log, not a red warning: most strips read fine, and if strips are refused or read wrongly, choose fewer patches per page. When you set the patch size yourself, or the patches are 8 mm or shorter (where testers really had misreads), it stays a warning.
- **A note when a chart without spacers has neighbouring patches that cannot be told apart** (for example two whites next to each other along a strip), in Create Chart, with what helps. Nothing is refused or moved.
- **“Keep very dark patches away from very light ones”** (Create Chart, under Randomisation; off by default): on a chart in fixed order without spacers it swaps as few patches as it can, so that no very dark patch sits straight next to a very light one along a strip. The log names every patch that moved. Whether it means fewer refused strips has not been measured on real prints yet, which is why it is off by default.
- **Guided asks before laying out a run's own patch set on a different number of pages than you chose.** A run whose patch set you made, edited or loaded yourself keeps that set when you press Generate in Guided. When that set takes more or fewer pages than “Number of pages” asks for, ChromIQ now asks, with three answers: make a new patch set that fills the pages you chose; keep your own patches and lay them out again (on a randomised chart their order is shuffled again, so you get a new chart to print); or do not generate at all, which changes nothing (the default, and what Escape and Return do). If your chart is already printed, choose “Do not generate” and measure the sheets you have. Before, it laid out your own set on however many pages it needed without a word.

### Changed
- **The measurement condition is always written into a measurement**, also when “Spectral filter type (-F)” is off: M0 for the i1Pro 3, and for the i1Pro or i1Pro 2 when it has no UV-cut filter. Nothing is written where the condition cannot be known. The ruler diagnostics file (beta) records it too, together with which question each strip got and what you answered.
- **Resuming or merging measurements taken under different measurement conditions is now refused in cases 4.3.38 allowed or asked about.** A measurement taken with -F off now says M0, so ChromIQ knows it differs from an M1 or M2 measurement. Continuing it with -F set to another condition is refused, and the window says to switch -F off again as it was when you started; merging or averaging it with an M1 or M2 measurement is refused. Readings taken under different light do not belong in one file, because optical brighteners read differently under each. Measurements made before 4.3.39 record no condition and are treated exactly as before.
- **i1iSis charts (beta): nothing is printed twice on a sheet with the notes band.** The name line at the top leaves out what the notes band on that page already shows (the ChromIQ logo, the chart's name, the page number). The Create Chart log names where the strip letters and the row numbers go.
- **i1iSis charts (beta): importing an i1iSis measurement also checks its colours.** A measurement whose colours clearly do not fit the chart (the sheet fed the wrong way round, or another printout) is refused with the reason; when the colours cannot tell, it is filed as before and the log says so.

### Honest limits
- **No real i1iSis has read a ChromIQ sheet yet.** If you own one, please try it and tell us.
- **The i1iO “Measure Chart” import rests on one real file** and cannot check the aim on very small or very uniform charts (see above).

## v4.3.38

**For everyone updating from 4.3.37: two beta options for X-Rite instruments. The ruler check works with the i1Pro 2 again, now that a tester has confirmed with a real i1Pro 2 that 4.3.37's rebuilt lights behave as described. And a new beta option, “X-Rite i1iSis charts”, makes charts for the i1iSis family that you measure in X-Rite's i1Profiler. With every beta option off, ChromIQ works exactly as 4.3.37, except that the old “i1iSis (via i1Profiler)” entry in Create Chart is gone. Your charts, measurements and profiles do not change.**

### New
- **Charts for the X-Rite i1iSis family (beta, off by default).** Preferences → Beta → “X-Rite i1iSis charts (beta)” adds “i1iSis family” to the Instrument list of Guided and Manual, with a choice for the XL models' wider sheets. ChromIQ lays the chart out exactly as X-Rite's chart rules and i1Profiler 3.8.8 lay it out (the black bar, a diamond at both ends of every row, 6 × 6 mm patches without gaps by default), and saves an i1Profiler test chart (`.txf`) beside it that makes i1Profiler expect exactly that sheet.
  - **You measure in i1Profiler, not in ChromIQ.** Measure the printed sheet in i1Profiler, then bring the measurement back with Import Measurement. When you press Start on such a chart, the Measure tab explains the steps.
  - **One page at a time for now:** importing a measurement of several pages is not supported yet.
  - In Manual nearly every layout option stays open, including a notes band in the header (off by default).
  - **Nobody on the team owns an i1iSis, so no real i1iSis has read such a sheet yet.** If you own one, please try it and tell us.
- **The i1Profiler patch set (`.pxf`) of an i1iSis chart names the i1iSis or the i1iSis XL**, as i1Profiler itself does (only while that beta option is on). Every other chart's file is unchanged.
- **The ruler check works with the i1Pro 2 again (beta).** 4.3.36 and 4.3.37 paused it for the i1Pro 2 so that only one thing changed at a time. It is back exactly as 4.3.35 sent it to the instrument: two extra switches in the measure command and the ruler channel read during the strip. It only checks, writes nothing into the instrument's memory, and reads the strip the usual way when the ruler data is missing or late. It also gets everything added since: the diagnostics file groups ChromIQ's own charts correctly, records the measurement condition, and says why a strip could not be read.
  - **What has been confirmed on a real i1Pro 2 is one strip**, in a tester's log: it was read normally, and the ruler counted cleanly along the whole strip in one direction. Nothing more yet.
  - **What you will see:** after every strip, the Measure log shows how far, which way and how fast the instrument moved. The diagnostics file in the run's “reports” folder (“ruler_diagnostics_” with the date and time) is what we would most like to receive.
  - **Please try the lights and the ruler check one at a time first**, so that if something goes wrong we know which one it was. Both together have been checked on a simulated instrument only.
- **The question about a strip whose direction does not agree with the ruler now also comes with an i1Pro 2** (ruler check beta). It uses only which way the ruler moved, compared with most of your other strips, so it works the same for both instruments. It now says plainly that the ruler and the saved readings disagree and that ChromIQ cannot tell which of the two is wrong.

### Changed
- **The lights help says what a tester confirmed** (beta): on 14 November 2026 a tester confirmed with a real i1Pro 2 on Windows that the lights behave as described. Whether the “lost communication” window is gone for good has not been confirmed yet.
- **French:** the strings changed in 4.3.36 and 4.3.37 now say “calibration”, like the rest of the French translation, instead of “étalonnage”.

### Fixed
- **i1iO charts (beta): the i1Profiler export of an i1iO chart now names the right measuring device.** Its patch set (`.pxf`) said “i1iSis”; it now says “i1iO 2”, the name i1Profiler's own i1iO charts carry (found from a real i1iO owner's files). This applies only while “X-Rite i1iO support (beta)” is on, whatever the i1iSis option says. With it off, and for every other instrument, the file is byte for byte as before.

### Removed
- **The Instrument entry “i1iSis (via i1Profiler)”.** It printed an i1Pro chart that an i1iSis could not read, and the new beta option replaces it. A saved setting that still names it opens on the i1Pro and A4, and nothing is changed until you save.

### Checked
- With the lights and the ruler check each off and on, on a simulated i1Pro 2 that loses a measurement when a light changes too shortly before it: no measurement lost, no light command during a reading, and the ruler adds nothing but its two switches. With both options off, and with the ruler off for every lights setting, an i1Pro 2 gets byte for byte what 4.3.37 sent it; an i1Pro 3 gets what 4.3.37 sent it in every combination.

## v4.3.37

**For everyone updating from 4.3.36: fixes for measuring. With the lights beta option on, an X-Rite i1Pro 2 now gets its lights in the same order as X-Rite's own program, i1Profiler, which a tester's log shows should stop the readings that ended with “The instrument lost communication with the computer”; this has not yet been confirmed on a real i1Pro 2. And continuing a measurement with “High resolution spectral mode (-H)” set differently from when it was started can no longer lose the strips you read: ChromIQ now asks before anything is measured. A strip that the instrument reader saved back to front is now also found when the print is far from the chart's design colours, and with the ruler check beta an i1Pro 3 asks about such a strip. With every beta option off, ChromIQ measures exactly as 4.3.36, apart from two new questions that are not beta: one before continuing a measurement at another spectral resolution, and one about a strip that matches the chart far better turned round. Your charts, measurements and profiles do not change.**

### New
- **The ruler check asks about a strip saved the other way round (beta, i1Pro 3).** When the ruler says the instrument moved the same way as on the other strips, but the readings were saved as if the strip had been read the other way round, ChromIQ asks whether to read the strip again or keep it. Which way is “the same way” is learned from most of the strips you have read, not from the first one. ChromIQ never changes a reading by itself.

### Changed
- **The i1Pro 2's lights follow i1Profiler's order (beta).** A tester sent us the log of several sessions with an i1Pro 2. It shows that a reading lost its first part about two times in three whenever ChromIQ had changed the instrument's light a few hundredths of a second before it measured, whichever light it was, and never when no light had changed. That includes the ready light that 4.3.36 still used, so 4.3.36 did not cure it. X-Rite's i1Profiler, recorded on the same instrument, never changes the light between your button press and the reading: it measures with whatever light is showing, and changes the light only after a reading. ChromIQ now does the same on an i1Pro 2:
  - **no light command while you read**: from the button press to the end of the reading, nothing is sent to the lights;
  - **about two seconds of quiet after every light change** before the instrument measures. If you press the button sooner, the reading starts a moment later, and the Measure log says so once. So after pressing, keep the instrument still on the white paper before the strip until it beeps, which can be up to about two seconds later than usual, and start sliding at the beep. If you stop a measurement during this wait, the lights are switched off at once;
  - **the lights you see:** white when ChromIQ connects, off while it calibrates, then a softly pulsing white; with “Ready light and result signals” also green twice after a reading ChromIQ accepted and red twice when it asks you to look at the screen. ChromIQ no longer sends a pulsing light of its own after Retry or when no verdict came, because i1Profiler never does;
  - **“During a reading” makes no difference on an i1Pro 2 any more**: the light stays as it is during a reading with either choice. Your choice is kept and still applies to the i1Pro 3;
  - only light patterns recorded from i1Profiler are sent, nothing new. **This has not yet been confirmed on a real i1Pro 2**: a tester's page read without a single “lost communication” window is what will confirm it. If you see that window with the option on, please switch the option off and tell us.
- **The i1Pro 3 is not affected.** Its lights work exactly as in 4.3.36. They have not been confirmed on a real i1Pro 3 either: if “The instrument lost communication with the computer” appears with the option on, please switch it off and tell us.
- **The ruler check stays paused for the i1Pro 2 (beta)**, as in 4.3.36, so that only one thing changes at a time.

### Fixed
- **Continuing a measurement with “High resolution spectral mode (-H)” set differently no longer loses the strips you read.** A tester continued a measurement (“Refine / resume”) that had been taken without high resolution, with it switched on. All readings in one measurement file must have the same spectral resolution, but the instrument reader only checks that when it saves, after the strips have been read. So it stopped at the end, ChromIQ took that for a lost connection and tried again with ArgyllCMS's own chartread, which stopped the same way, and the strips just read were lost. Now ChromIQ compares the two before anything is measured and, when they differ, asks: one button continues the measurement at the resolution it was started with, for this measurement only (your setting stays as it is), and Cancel starts nothing. It works in both directions. A measurement taken in high resolution cannot be continued at all with an instrument that has no high-resolution mode, and ChromIQ now says so before anything is measured instead of starting. Should the reader ever stop for this reason, ChromIQ now says so and no longer calls it a lost connection or tries again with chartread.
- **A strip saved back to front is now found even when the print is far from the chart's design colours.** A tester's i1Pro 3 measurement of a chart in plain order had one strip saved back to front by the instrument reader's strip recognition: every patch of it had the colour of another patch. ChromIQ's own check for this asked the strip to fit its design colours well once turned round, and a real print rarely does, so it said nothing. It now also compares the strip as saved with the strip turned round, and asks you to read it again when turned round fits far better. This also covers a strip scanned from the last patch to the first with bidirectional recognition switched off (“Bidirectional disabled (-B)”), which the reader then saves as it was read, without a warning. On the tester's measurement it finds that one strip and none of the 15 others.
- **The ruler diagnostics file now also says why a strip could not be read** (beta), in the reader's own words, such as “Not enough patches”: those strips are the most useful ones for improving the ruler check.
- **The ruler diagnostics file groups ChromIQ's own charts correctly** (beta). On a chart whose strips are numbered and whose patches are lettered, such as “9I”, every patch was taken for a strip of its own, so the file held no strip sizes and the question about a strip not read all the way could never be asked. The file now also records which build of the chart-reading engine made it, and the measurement condition you chose (M0, M1, M2 or M3), or none when you measured without “Spectral filter type (-F)”.
- **The ruler check's help no longer says that every measurement writes a diagnostics file**: with the paused i1Pro 2 none is written.

## v4.3.36

**For everyone updating from 4.3.35: this is a small safety update for two beta options and the X-Rite i1Pro 2. A tester who used the lights beta option with a real i1Pro 2 found that, with the green / red result signals on, the strip after every accepted one could fail with “The instrument lost communication with the computer”. Until a change has been tried and confirmed on a real i1Pro 2, ChromIQ 4.3.36 pauses the result signals and “Left on during a reading” for the i1Pro 2, and also pauses the ruler check for it. Both options stay beta and off by default. With any instrument other than an i1Pro 2, ChromIQ measures exactly as 4.3.35, and your charts, measurements and profiles do not change; the only addition is a new technical line after a communication failure (see below).**

**If you see “The instrument lost communication with the computer” with the lights option on in 4.3.34 or 4.3.35: please update, or set both “What the lights show” and “During a reading” to their first choice, or switch the lights option off.**

### Changed
- **The i1Pro 2's result signals are paused (lights beta).** A tester's own i1Pro 2, on Windows, showed the green and red signals correctly, but the next strip after every accepted one then failed with “The instrument lost communication with the computer”; Retry worked. The likely cause, not proven yet: just before such a reading, ChromIQ replaced a light pattern that was still playing on the instrument with an “off” pattern and started measuring a moment later, a step that neither X-Rite's i1Profiler nor ChromIQ 4.3.33 ever sent. So, whatever you choose under “What the lights show” and “During a reading”, an i1Pro 2 now gets only the ready light, exactly as with the first choice of each: white while it waits for you, and no light while it calibrates or measures. That is what ChromIQ 4.3.33 sent.
  - **“Left on during a reading” is paused for the i1Pro 2 too**, to be on the safe side: before a calibration it puts the same kind of “off” over a running pattern.
  - **Your choices are kept.** They apply again when the paused parts come back. The Measure log says once, at the start of a measurement with an i1Pro 2, which of your choices is paused.
- **The ruler check is paused for the i1Pro 2 (beta).** On an i1Pro 2 it needs two extra switches in the measure command and a ruler channel read during the strip, and that has never been tried on a real instrument. With the option on, an i1Pro 2 is now measured exactly as with it off, no ruler diagnostics file is written, and the Measure log says so once. It stays paused until it has been tried step by step on a real i1Pro 2.
- **The i1Pro 3 is not affected.** Its lights and the ruler check work exactly as in 4.3.35: nothing new is sent to it. Its lights have not been tried on a real i1Pro 3 with ChromIQ yet.
- **The lights confirmation in Preferences › Beta** no longer names a ChromIQ version for the ready light, and the help of both options says what is paused and why.

### Fixed
- **A lost connection now says which step failed.** When a strip or patch reading with an X-Rite i1Pro, i1Pro 2 or i1Pro 3 ends with a communication failure, the ChromIQ chart-reading engine now records which USB step failed: the measure trigger, the measurement data read, the button read, a light command or the ruler read, with the instrument's error code, how long it took and the last light pattern sent. All of it goes into ChromIQ's log file, and the bottom of the “Strip Read Failed” window shows it in one short line, “Technical detail for a report”, which helps us find the cause when you report it. The engine only watches the transfers: it sends, retries and resets nothing new, and the window's buttons work as before.
- **A failed light command is named correctly in the log.** When a light command failed, the log named it wrongly: for an i1Pro 2, every light pattern except the white one was logged as “off”; for an i1Pro 3, every pattern except the off was logged as “pattern”. The log now names the pattern that failed.

## v4.3.35

**For everyone updating from 4.3.34: the lights beta option now gives the X-Rite i1Pro 3 and i1Pro 3 Plus the same two choices as the i1Pro 2, and a new beta option uses the ruler of an i1Pro 2 or i1Pro 3 to check each strip you read. Both are off by default, and neither has been tried by the project on real hardware, so if you own one of these instruments and would like to help test, you are very welcome. On the Create Chart tab a small round button now folds away the two boxes under the chart preview, and the page buttons of a chart with several pages sit together in the middle. Among the fixes: a project name that ChromIQ corrected, or one given in the naming window, could build the new project with the previous project's paper and settings. With every beta option off, your charts, measurements and profiles are made as in 4.3.34, except where one of the fixes below changes the result; on screen, the fold button and the page buttons look different.**

### New
- **Result signals for the lights of an X-Rite i1Pro 3 too (beta).** The two choices of “X-Rite i1Pro 2 and i1Pro 3: show the instrument's state with its lights (beta)” in Preferences › Beta now apply to the i1Pro 3 and i1Pro 3 Plus as well, and are now called “What the lights show” and “During a reading”.
  - **What the lights show:** with “Ready light and result signals (green / red)” an i1Pro 3 blinks green twice after a strip or patch that ChromIQ accepted and red twice when ChromIQ wants you to look at the screen, just like an i1Pro 2. The first choice is now called “Ready light; the instrument's own green / red (i1Pro 3)”: on an i1Pro 2 it shows the ready light only, as before; on an i1Pro 3 it shows what 4.3.34 showed, where green and red only say whether the instrument itself took a reading.
  - **During a reading:** “Left on during a reading” now also sends an i1Pro 3 no off command before a reading started with the instrument's button, as i1Profiler does; before a calibration, and before a reading started from the keyboard, the off is still sent.
  - **If you switched this on in 4.3.34:** your i1Pro 3 now uses “Ready light and result signals”, the default then (the choice was labelled for the i1Pro 2 only in 4.3.34): green and red now follow ChromIQ's verdict on the strip. Choose “Ready light; the instrument's own green / red (i1Pro 3)” to keep what your i1Pro 3 showed before. With that choice and “Off during a reading”, an i1Pro 2 and an i1Pro 3 receive exactly what 4.3.34 sent.
  - The patterns are the ones X-Rite's i1Profiler sends, recorded on users' own instruments. The measurement log names the i1Pro 3's firmware. Nobody on the project owns an i1Pro 3, so this has not been tried on a real instrument yet.
- **A ruler check for the X-Rite i1Pro 2 and i1Pro 3 (beta).** A new option in Preferences › Beta, “X-Rite i1Pro 2 and i1Pro 3: check each strip with the ruler (beta)”, off by default. When you scan a strip, the instrument slides along its plastic ruler and counts the stripes on it, so it can tell how far it moved, in which direction and how fast; X-Rite's i1Profiler uses this on every strip. With the option on, the ChromIQ chart-reading engine uses the ruler to check each strip:
  - After every strip the Measure log shows how far, which way and how fast the instrument moved. When ChromIQ has accepted a strip but the ruler says the instrument clearly did not pass over all of its patches, ChromIQ asks whether you would like to read that strip again.
  - **It only checks, and never changes a measurement.** The colour values, and which reading belongs to which patch, are worked out exactly as without the option. When the ruler data is missing or incomplete, the strip is read the usual way and the log says so.
  - **What the instrument receives:** an i1Pro 3 already reports its ruler on every strip, so nothing new is sent to it. An i1Pro 2 is asked for its ruler while a strip is read, the way i1Profiler asks for it: two extra switches in the measure command, and its ruler channel is read during the strip. Nothing is ever written into the instrument's memory, and if anything about the ruler looks unusual, ChromIQ stops using it for the rest of the measurement and says so in the log. On a Mac, if an i1Pro 2's ruler signal does not end by itself, ChromIQ ends it on the computer's side when the instrument is let go.
  - **A diagnostics file:** every measurement with the option on writes a small file into the run's “reports” folder, named “ruler_diagnostics_” with the date and time; the Measure log names it. It holds how the instrument moved along the ruler, where the patches were found, the chart's layout, and a coarse brightness trace in three colour bands, relative to the paper, from which the rough colour of each patch can be seen. It holds no serial number, no calibration data, no file paths and no names.
  - Nobody on the project owns an i1Pro 2 or an i1Pro 3, so the option has not been tried on a real instrument yet. If you have one, you are very welcome to test it, and sending us the diagnostics file in the ChromIQ forum thread or on GitHub helps.
- **Fold away the two boxes under the chart preview.** On the Create Chart tab, a small round button in the bottom right corner of the chart preview hides “Measured from Preview” and “Chart layout information” together, and the preview takes their room; a second click shows them again. While they are hidden, a small badge beside the button repeats what they say: a green tick for “Margins: OK”, the number of warnings in red, or the number of notices in grey, with the words in its tooltip; a click on the badge shows the boxes again. ChromIQ remembers whether the boxes are shown or hidden, the same in Guided and Manual mode.

### Changed
- **The page buttons sit together in the middle.** For a chart with several pages, the buttons for the previous and the next page and the page number now stand together in the middle under the preview on the Create Chart, Print Chart and Measure tabs, and they no longer move while you go through the pages. In a very narrow window they show only their arrows, with their words in the tooltip.

### Fixed
- **A new project could be built with the previous project's paper and settings.** When you typed a new project name with a file ending, such as “Name.icc”, and ChromIQ took the ending off, or when you gave the name in the window that asks for one, ChromIQ treated the name as if it had set it itself, loaded the settings of the project that was open, and built the new project from them, for example on A4 although you had chosen Letter. A name you give is now always treated as typed, and the new project is built with what you chose.
- **Picking the saved preset that is already shown loads it again.** In Manual mode, choosing the saved preset that is already selected in the presets list did nothing, even when you had changed its margins, paper or other settings since. It now loads the preset again when the screen differs from it. Picked again, it only loads: it does not rebuild the chart, even for a preset saved to build the chart at once, and the log says so. A first pick of a preset works as before.
- **Choosing “none” in the presets list keeps your instrument.** It used to put the instrument back to the saved default or the i1Pro, while the layout panel kept the one you had chosen. The instrument now stays as you chose it everywhere; only the preset is taken away.
- **The layout preset bar in Manual mode no longer counts the layout as changed right after “Reset to preset”.** For the i1Pro, the i1Pro 3, the ColorMunki, the SpectroScan and the CR30, the same layout was written in two slightly different ways, so “Reset to preset” and the button beside it stayed available after a reset as if you had changed something.
- **The Measure tab no longer takes keys when no reading is running.** Around the start and the end of a measurement there were moments when ChromIQ caught every key pressed in the app for the instrument reader, although no reader was running to receive it. Keys now go to the reader only while it is really running; while you measure, nothing changes.
- **i1iO custom paper sizes (beta).** Choosing another paper and going back to the custom size no longer turns a size while you are still typing it. Switching from the i1iO to another instrument turns a size typed lying down, and its note comes back with it. When you press Generate, the boxes first show the size that is built, with its note.
- **An empty chart preview no longer shows the previous chart's warning.** When ChromIQ refused a chart, for example an i1iO sheet too large for the table's arm, the preview went empty but “Measured from Preview” still showed the previous chart's “1 warning”.

### For developers
- **A counter in ArgyllCMS's shared USB code is now updated atomically** in the copy the ChromIQ chart-reading engine is built from, because the ruler check reads the instrument from a further thread. This code is used for every USB instrument the engine drives; nothing sent to any instrument changes.

## v4.3.34

**For everyone updating from 4.3.33: both beta options in Preferences › Beta have grown, and both are still off by default. The i1iO chart option has many more layout choices: label options, a clip border for notes, smaller and custom paper sizes, and everything you set is kept in your defaults and presets. The lights option for the X-Rite i1Pro 2 can now also show the result of every strip in green or red. Neither option has been tested by the project on real hardware yet, so please treat them as a first try; if you have an i1iO or an i1Pro 2 and would like to help test, you are very welcome. With every beta option off, ChromIQ works exactly as 4.3.33, and your charts, measurements and profiles do not change.**

### New
- **More choices for i1iO charts (beta).** With “X-Rite i1iO support (beta)” on, the i1iO chart now offers nearly every layout option the other instruments have, and its defaults stay the safe choice for the table:
  - **Label options:** the patterns of the strip letters and patch numbers, their typeface, bold and italic, underline, alignment, offsets and text distances, and the typeface and size of the sheet text.
  - **A clip border** for notes along one long edge of the sheet, as an option that is off by default, in Guided and in Manual mode.
  - **More layout options in Manual mode:** the chart offset, the edge spacers, the strip length limit, the ruler helper markers and the text distances, which were greyed before, now work as for the other instruments. Only the few controls that have no meaning for the table stay greyed, and each says why.
  - **Smaller and custom paper sizes:** besides A4 and Letter, Guided offers smaller sheets such as A5, 13 × 18 cm and 10 × 15 cm, and in Manual mode you can type any custom size up to the area the table's arm can reach. A sheet larger than A4 or Letter in one direction is built with a warning that no sheet of that size has been tried on a table yet, and a custom size typed lying down is turned upright for you, with a note in the log.
  - **Everything is kept:** every i1iO option is saved with Save as Defaults, in presets and with each target, like the options of the other instruments, and switching from the i1iO to another instrument and back gives each one its own settings back.
  - The letters, numbers, notes and the line with the chart's name keep at least 2 mm from each other and from the strips. When a setting may make the chart harder for the table to read, ChromIQ builds it and says so in the log, and it refuses only a layout it cannot print or the table cannot measure at all, saying why and what to change.
- **Result signals for the lights of an X-Rite i1Pro 2 (beta).** With “X-Rite i1Pro 2 and i1Pro 3: show the instrument's state with its lights (beta)” on, there are two new choices for the i1Pro 2 in Preferences › Beta:
  - **What the lights show:** “Ready light and result signals (green / red)” shows a softly pulsing white light while the instrument waits for you, a green blink twice after a strip or patch that ChromIQ accepted, and a red blink twice when ChromIQ wants you to look at the screen, for example to read a strip again. “Ready light only” works as in 4.3.33. If you already had the option on in 4.3.33, you keep “Ready light only” until you change it; if you switch it on now, the result signals are chosen for you.
  - **During a reading:** “Off during a reading” (the default) switches the lights off before every calibration and reading, as in 4.3.33. “Left on during a reading” does not switch them off before a strip you read by hand, as i1Profiler does, except before the first reading after connecting when no calibration was needed.

  The patterns are the ones X-Rite's i1Profiler showed on a user's own i1Pro 2, recorded on firmware 634; the measurement log names your instrument's firmware, so you can tell us if yours differs. The lights are used only while you measure a chart with the ChromIQ chart-reading engine, not with ArgyllCMS's own chartread. The i1Pro 3 behaves as in 4.3.33, and every other instrument is unchanged.

### Changed
- **i1iO charts in Guided mode keep the line with the chart's name and page number when the aiming crosses are off.** The room the crosses used is now kept for that line, so switching the crosses off in Guided mode no longer adds patches. In Manual mode, with smaller margins, more patches can still fit.
- **i1iO charts made with 4.3.33 open as before, but may lay out differently when you generate them again**, because the i1iO layout has new options and clearances.

### For developers
- **A guide for adding a measuring instrument** (`docs/adding_an_instrument.md`), with a strict checklist for coding agents and reviewers (`docs/adding_an_instrument_checklist.md`): what an instrument needs, in the order of the work, and how owners of an unsupported instrument can help without writing code.
- **Three tools that compare an instrument with the others:** `tests/test_instrument_parity.py` with `scripts/instrument_parity.py` checks every Create Chart control, every saved option, instrument switching, run types and the label style against the i1Pro, with every known difference written down with its reason; `scripts/instrument_parity_drive.py` drives the same sequence in the real window for each instrument and puts the photographs side by side; and `scripts/compare_with_release.py` builds the same charts with a release and with your tree and compares every file byte for byte.

## v4.3.33

**For everyone updating from 4.3.32: there are two new beta options in Preferences › Beta, both off by default. One prepares ChromIQ for the X-Rite i1iO scanning table: it makes charts for the table, and measuring with the table comes in a later version. The other lets ChromIQ switch the lights of an X-Rite i1Pro 2 or i1Pro 3 while you measure. Neither option has been tested by the project on real hardware yet, so please treat them as a first try, and if you have an i1iO, an i1Pro 2 or an i1Pro 3 and would like to help test, you are very welcome. The chart file that ChromIQ writes for i1Profiler now carries ChromIQ's patch names. With both options off, ChromIQ works exactly as before, and your charts, measurements and profiles do not change.**

### New
- **Charts for the X-Rite i1iO scanning table (beta).** A new option in Preferences › Beta, “X-Rite i1iO support (beta)”, off by default. When you turn it on, a window explains what the option does today and asks you to confirm. Create Chart then offers “i1iO 2 + i1Pro 2” in Guided and in Manual mode, and the Verification and Calibration run types make charts for the table too. The chart is printed on an ordinary upright A4 or Letter sheet that you lay on the table a quarter turn clockwise, so its strips run along the arm. Held the way it lies on the table, it reads like text: strip A at the top, each strip's letter at its left end and the patch numbers 1, 2, 3 from left to right along the top, with three numbered crosses in the corners to aim the table's sight at. The crosses are an option (“Aiming crosses”, on by default, in Guided and Manual mode): without them a sheet holds a few more patches, and you aim at the centres of three corner patches instead, which ChromIQ fills with clearly visible colours; the chart remembers which way it was made, so ChromIQ can tell you later what to aim at. ChromIQ shows the chart the same way on screen, and the paper is listed as A4 or Letter landscape. In Manual mode most layout settings work as for other charts, within the table's limits. This version only makes charts: it sends nothing to the table, and when you press Start on the Measure tab, ChromIQ explains that measuring with the table is not available yet and how you can measure today. Only the i1iO 2 with an i1Pro 2 is supported.
- **The lights of an X-Rite i1Pro 2 or i1Pro 3 (beta).** A new option in Preferences › Beta, off by default. With an i1Pro 2, the instrument's lights are white while it waits for you, and ChromIQ switches them off while it calibrates or measures and when the measurement ends. If a measurement with an i1Pro 2 ever ended before ChromIQ could switch the lights off, for example after a crash, ChromIQ asks you at the next Start to unplug the instrument and plug it in again before it connects, because the instrument can be disturbed at start-up while its lights are still on. With an i1Pro 3, the lights behave as without the option while it calibrates or measures, and afterwards show the same patterns as in X-Rite's i1Profiler: a green blink after a reading and a slowly breathing white light while it waits. Every other instrument is unchanged, and with the option off ChromIQ sends nothing new to the instrument.

### Changed
- **The chart file for i1Profiler now carries ChromIQ's patch names.** The turned test chart file (.txf) that the beta option writes for i1Profiler now gives every patch the name printed on your sheet, such as 7G, so the names appear in i1Profiler's measurement files, and other programs that read them can show them instead of i1Profiler's own grid position. Importing such a measurement into ChromIQ works exactly as before. Thanks to the tester on the printerknowledge forum who asked for this.
- **The help of the ChromIQ chart-reading engine** (Preferences › Measurement) now says that the engine also sends the i1Pro 2 and the i1Pro 3 the commands that switch their lights when that beta option is on, and nothing else.

## v4.3.32

**For everyone updating from 4.3.31: you can now drag files and folders from your file manager and drop them on almost every file and folder row in ChromIQ instead of using its browse button, and in the Measurement info window the notice about files that were not added now names each file and the reason, in the app's own colours. An argument that starts with “=” is now quoted in the ArgyllCMS command boxes, so the command pastes correctly into zsh on macOS, and the beta option “Darkest black” has moved to the Build Profile tab. Your charts, measurements and profiles do not change.**

### New
- **Drag and drop for files and folders.** You can now drag a file or folder from Finder (File Explorer on Windows, your file manager on Linux) and drop it on almost every row where ChromIQ asks for one, instead of using that row's browse button. A dropped file does exactly what choosing it with the browse button does, with the same questions and the same checks. While you drag over a row that can take what you are holding, the row is outlined in the colour of its tab or tool window. A file of the wrong kind, a greyed-out row and a window that is busy accept nothing. It works in:
  - the Tools windows, Profile info, Soft-proof and the Measurement Report, where a list such as the files to average or the measurements of a report takes several files at once;
  - the Measurement info window (Tools › Inspect a measurement), where the “Other readings” list takes several readings at once;
  - the file rows of the Create Chart, Measure, Check & Refine and Build Profile tabs;
  - the folder rows in Preferences.

  Some places deliberately take no drop, because one wrong drop there would change too much without a question: opening a project or a chart, Load patch set, Load image on the Print Chart tab, every window where you choose where to save or export, imports that write at once, and the chart patch set editor. Thanks to jctay on the printerknowledge forum for the suggestion.

### Fixed
- **The notice about files that were not added is clearer.** When some of the files you chose or dropped are not added to “Other readings”, the notice now names each of them and says why: already in the list, the list is full, a folder, a kind of file ChromIQ cannot read, or a file that could not be found. It used to give only a number, and only when the list was full. It now uses the app's own warning colours in every appearance instead of a blue that belongs to none of them, it no longer has a thicker line at the bottom in the neutral appearance, and the window now makes room for it, so the buttons at the bottom no longer cover the last details.
- **An argument that starts with “=” was not quoted in the ArgyllCMS command boxes.** zsh, the shell macOS uses by default, reads a word that starts with “=” as the name of a program, so a copied command could stop with “not found”. ChromIQ now puts such an argument in quotes, and the command pastes correctly into zsh.

### Changed
- **The beta option “Darkest black” has moved to the Build Profile tab.** This option of the beta “ChromIQ profile engine (beta)” is no longer in Preferences › Beta but in the Build Profile tab (Manual mode), beside “Keep the original hue”. Each printer project keeps its own choice, you can save it as a default and in a preset, and if you had chosen “Deepest” before, that choice is carried over. Guided mode builds with Neutral. If the beta option is off, nothing changes.

## v4.3.31

**For everyone updating from 4.3.30: the Measurement info window (Tools › Inspect a measurement) can now compare your measurement with other readings of the same chart, and a turned i1Profiler measurement saved on another grid is now checked by its colours and imported when they clearly match. ChromIQ no longer quits unexpectedly on macOS 27.2 when it shows the busy pointer, i1Profiler text files with decimal commas are imported, and the beta option “ChromIQ profile engine (beta)” has minor changes. Your charts, measurements and profiles do not change.**

### New
- **Compare a measurement with other readings of the same chart.** In the Measurement info window (Tools › Inspect a measurement) you can add one or several other readings of the same chart (up to nine), for example the same printed sheet measured again or a second print. ChromIQ pairs every patch with the same patch in each reading and shows how far apart they are as ΔE₀₀ (about 1 is a difference you can just see): the average, the median, the 95th percentile and the largest difference, how many patches lie above a tolerance you choose, the patches that differ most, and a summary for every strip, so a strip that slipped or was read in the wrong place stands out. With three or more readings it also tells you how repeatable your readings are, which reading stands apart from the rest when one clearly does, or that the readings fall into groups. A reading can be a measurement file (.ti3), a CGATS text file with XYZ or L\*a\*b\* values, or an i1Profiler measurement (.mxf or .cxf). Before comparing, ChromIQ checks that the files hold the same chart and refuses files of different charts instead of comparing the wrong patches. Nothing is ever changed: not your measurement, not the other readings, and no profile. Please keep in mind that readings can show where they disagree, but not which of them is right: a reading that stands apart is a strong hint, not a proof, so measure the doubtful patches once more. Thanks to jctay on the printerknowledge forum for asking for this.
- **A turned i1Profiler measurement saved on another grid is checked by its colours.** When the file shows a different grid from the one the how-to note asks for, this usually means the page settings in i1Profiler were changed after measuring, which keeps every measurement on its own patch. It can also mean that the chart was measured on the wrong grid. ChromIQ now compares the colours the instrument measured with the colours your chart should have on every patch. When they clearly match, the measurement is imported and a message tells you what was checked. When they clearly do not match, or ChromIQ cannot tell (for example on a small chart, or one whose patches are sorted by colour), the file is refused as before, with the reason and how to fix it without measuring again. Thanks to jctay on the printerknowledge forum for the files that showed this.

### Fixed
- **ChromIQ could quit unexpectedly on macOS 27.2 while it showed the wait pointer.** On macOS 27.2, asking for the wait pointer ended the program, which we measured in test programs. ChromIQ used it in four places: Tools › CR30 Bluetooth report, Create Chart when it checked whether a loaded patch set is one it can make again, generating a chart From profile gamut, and printing a verification chart through its profile. All four now show the busy pointer instead, which did not cause this.
- **Measurement info and Profile info showed a dark band at the top and bottom of their scrolling details.** In the light and neutral appearances the soft fade at the edges of the details was drawn in the dark colour. It now takes the window's own appearance and follows a switch of appearance.
- **i1Profiler text files (.txt) with decimal commas were refused.** On a computer that writes numbers with a comma, such as one set to German, i1Profiler also saves its CGATS text files with commas, and the import stopped with a txt2ti3 error. These files are now read by the same rule as the .mxf and .cxf files in 4.3.29: on the Measure tab, in Tools › Convert i1Profiler → TI3 and in the Build Profile import. ChromIQ reads a temporary copy, so your own file is never changed.

### Changed
- **Minor changes to the beta option “ChromIQ profile engine (beta)” in Preferences > Beta.** The option stays off unless you switch it on yourself, and with it off, ChromIQ builds your profiles with ArgyllCMS colprof exactly as before.

## v4.3.30

**For everyone updating from 4.3.29: Tools › Verify against reference works again. A measurement file (.ti3) can now be the reference, pasted values no longer need “3D difference map” to be ticked, and a reference of another chart is refused with an explanation instead of giving meaningless numbers. Your charts, measurements and profiles do not change.**

### Fixed
- **Pasted reference values only worked with “3D difference map” ticked.** Since 4.3.3, ChromIQ wrote the values you pasted into a temporary folder, but told the comparison tool (ArgyllCMS colverify) only the file's name, so the tool looked for it in the measurement's folder and stopped with “Unable to open file”. Only the run with the 3D map worked, because it copies the measurement into that folder too. The tool now gets the right path, also when a folder name contains spaces or letters such as ü.
- **A measurement file could not be used as the reference.** The help said you could load “a reference measurement file”, but choosing a .ti3 with “Load from file…” stopped with “Line 1 doesn't have three numbers: 'CTI3'”, because ChromIQ read every file as a plain list of numbers. A .ti3 or any other CGATS file with L\*a\*b\*, XYZ or spectral values is now handed to the comparison as it is, and the window shows which file is loaded, with a button to type or paste values instead. A file without patch numbers is paired with your measurement in the order of its list, like pasted values. Your own file is never changed.
- **A reference of another chart gave meaningless numbers.** The comparison pairs patches by their number, so a reference of a different chart, or one whose patch numbers were shifted, produced an average difference of 18 ΔE instead of an error. ChromIQ now checks first that both files hold the same chart (the same number of patches, every patch number present, and the same colour values for each patch number) and otherwise explains what does not match and what to do, without comparing anything. If the chart definition you chose is the one that does not match, the message says so, and the chart definition and the profile now have a Clear button.
- **The result counted one patch too few, and long messages were cut off.** For measurements that record where each patch sits on the sheet, the result said 615 patches for a chart of 616. The window's settings now scroll, so a long message is shown in full.

## v4.3.29

**For everyone updating from 4.3.28: i1Profiler measurements saved on a computer that writes numbers with a decimal comma (for example one set to German) are now read instead of refused, and the message for a turned i1Profiler measurement on another grid now explains what really happened and how to fix it without measuring again. On Windows, ChromIQ is now built in a way that should make a false alarm from antivirus programs less likely. Your charts, measurements and profiles do not change.**

### Fixed
- **i1Profiler measurements with decimal commas were refused.** On a computer set to a language that writes numbers with a comma, such as German, i1Profiler saves its measurements as “0,056192” instead of “0.056192”. ChromIQ said the file held something that is not a number and suggested measuring again, which was wrong advice: the measurement was fine. ChromIQ now reads these numbers, in the spectra, the colour values of the patches and the wavelength range. A file that mixes both ways of writing a number in one place, or that holds something that really is not a number, is still refused, so nothing is guessed. Thanks to jctay on the printerknowledge forum, whose files showed it.
- **The how-to note of the turned i1Profiler export named numbered strips wrongly.** On a chart whose strips are numbered instead of lettered, the note and the order file said “strip 1A” where the printed sheet says “1”. They now use the same name as the sheet.

### Changed
- **The message for a turned i1Profiler measurement on another grid explains what happened and how to fix it.** ChromIQ refuses a measurement of the turned i1Profiler chart when the file shows a different grid of patches from the one the how-to note asks for, and it still does, so that wrong readings can never reach your profile. But the message said the readings had been taken on the wrong patches, and that is often not true: if you change i1Profiler's page settings (such as the paper size) after measuring, i1Profiler rearranges the readings it already has to fit the new page and saves that grid, while every reading still belongs to its own patch. The message now explains both possibilities, and how to fix the first one without measuring again: open the measurement in i1Profiler, set the page settings back until i1Profiler shows the grid of step 5 again, save it once more and import that file. We checked this in i1Profiler itself: the readings stay exactly as they were. The how-to note has a new line under step 7 that says the same, and step 8 now correctly says that ChromIQ asks which measurement condition (M0, M1 or M2) to import when the file holds more than one. Thanks to jctay on the printerknowledge forum.
- **Windows: ChromIQ is built in a way that should make antivirus false alarms less likely.** Some antivirus programs, including Microsoft Defender, have reported ChromIQ as a threat. We checked the release that was reported: it was built by GitHub from our published source code, and nothing in it is harmful. Programs like ChromIQ are packed with a tool called PyInstaller, and the small starter program it puts in front of every packed app is shared by many programs, including some harmful ones, so antivirus programs that judge files by resemblance sometimes flag it. ChromIQ's starter program is now compiled from PyInstaller's source code during our own build, as PyInstaller's documentation recommends against such false alarms. Every file the build downloads is now checked against a fixed fingerprint, all of ChromIQ's own programs carry their name and version, and the build now starts the finished app once to check that it opens. This lowers the chance of a false alarm but cannot rule it out, because ChromIQ is not signed with a paid certificate. If your antivirus program still reports ChromIQ, please tell us the name of the detection it shows.

## v4.3.28

**For everyone updating from 4.3.27: the Measure tab opens without a pause when it shows a measured chart, and typing a project name no longer throws away a Create Chart setting you had changed but not yet generated. Your charts, measurements and profiles do not change.**

### Fixed
- **Typing a project name threw away Create Chart changes you had not generated yet.** With a project open, every letter you typed in “Printer profile project name” made ChromIQ save and reload the open run's chart settings. A setting you had changed but not yet applied with “Generate Chart” (for example the scale, or the number of patches) quietly jumped back to the chart's value, and the red note that says the change is not in this run's chart yet disappeared. Each letter also took about a tenth of a second. Typing a name now only changes the name: your unapplied settings stay as you set them, and the field reacts at once. Nothing else about the name changes: a rename is still offered when you leave the field, a project with a built profile still cannot be renamed, the line under the box still says straight away when the name belongs to another project, and ChromIQ still asks before it builds into that project.
- **The Measure tab took a moment to appear when it showed a measured chart.** With “Show overlay” on, ChromIQ worked out and drew the colours of every measured patch two or more times each time you switched to the Measure tab, even when nothing had changed. On a chart of about 1,200 patches that was 0.6 seconds, or more than a second after you accepted the offer to show the measurement. It now draws them once, and not at all when nothing they depend on has changed since the last time: switching to the tab takes less than a tenth of a second. Anything that does change the picture, such as a new reading, another run or chart, a limit changed in Preferences, a confirmed re-read or a changed calibration, still redraws it at once. The colours shown are exactly the same as before.

## v4.3.27

**For everyone updating from 4.3.26: Create Chart is much quicker with a chart of many pages. Turning the pages of the preview no longer makes you wait, and a layout change with Auto-update preview on comes back in about half the time or less. The patch estimate in Guided now counts what Guided will really build. Your charts, measurements and profiles do not change.**

### Fixed
- **Turning the pages of a chart in Create Chart was slow, and a layout change kept the window frozen for seconds.** When ChromIQ knows your printer's unprintable edges (the printer chosen on the Print tab), it checks whether anything on the chart would land there. That check read every page of the chart three times, ran twice after each layout change (once for Create Chart and once for the Print tab, even while it was hidden) and ran again on every page turn, although its answer is the same for every page. On a chart of 16 pages that cost about four seconds each time. ChromIQ now reads each page once and remembers the answer until the chart, the printer or the paper really changes. Measured on an 8-page chart: a page turn takes 0.04 seconds instead of 1.3, and a layout change freezes the window for about 1.2 seconds instead of 3. The note itself says exactly what it said before.
- **Guided showed the patch count of a Manual preset as its estimate.** If you had chosen a built-in preset in Manual (for example a ColorMunki A4 chart with 1224 patches) and then went to Guided, Guided's estimate and its “Chart layout information” still showed that preset's patches and pages, even after Generate. Guided does not use Manual's presets: it builds the chart from the settings you choose in Guided, so with 6 A4 pages it really made about 630 patches. The estimate now shows what Guided will build. In Manual, the preset is counted as before, and a patch set you loaded yourself with “Load patch set” still counts in both modes.
- **The estimate for a calibration chart showed the patch count of a loaded patch set.** A calibration chart is always made of ChromIQ's own calibration ramps, whatever patch set is loaded, but the estimate in Manual still promised the loaded set's patches. It now shows the calibration chart.

## v4.3.26

**For everyone updating from 4.3.25: ChromIQ's RGB patch sets for i1Profiler are now valid CxF3 files, so PatchTool reads them too, patch sets with values below 0 or above 100 are printed the way the profile sees them, and Build Profile explains shadows, black and black point compensation. If you use the Konica Minolta FD-9 beta, the page number and the clip border now read the right way up when you feed the sheet, and the clip border is on by default. Your charts, measurements and profiles do not change.**

### Changed
- **Build Profile explains shadows, black and black point compensation.** The help of “Profile Quality” has a new section: what black point compensation (BPC) in the program you print from does with a ChromIQ profile, why the darkest shadow steps can crowd together with Relative Colorimetric and BPC on (ArgyllCMS keeps the colorimetric black neutral, which is a little lighter than the deepest black the inks can reach; this is by design and shows more on matte paper), and what you can choose instead: BPC off for the deepest black and more punch, or Perceptual for a full black with separated steps and a usually small colour shift. It also says to judge the shadows on a printed step wedge, not only on the screen. The help of “B2A Table Quality” was wrong and is corrected: these tables are the ones printing through the profile uses, a lower setting makes the shadows and the black worse, and it is not a “maximum black” setting. Thanks to MeandmyET18100 and pharmacist on printerknowledge for the report and the discussion.
- **FD-9 (beta): the page number and the clip border read the right way up when you feed the sheet.** In 4.3.25 both were printed turned round, for someone holding the sheet by its far end. But you stand in front of the FD-9 and feed the sheet in from the front, so the arrow pointing up, away from you, is already the way you read it, and the turned text was upside down for you. Both are now printed upright, in the TIFF, the PDF and the preview, and ChromIQ still checks every page the way the FD-9 will see it before the chart is saved. Thanks to lessbones, who owns an FD-9, for testing it on real sheets.
- **FD-9 (beta): the FD-9 clip border is now on by default.** lessbones measured real sheets with it: the labels read fine and the FD-9 found its four marks every time. In Manual, a clip border you switched off stays off, also in a layout you saved with “Save as Defaults”. Guided has no clip-border setting for the FD-9, so an FD-9 chart made in Guided always has the clip border, with the Notes box; make the chart in Manual if you want it without. The free 33 mm at the end that goes in last stay as they are, because the FD-9 still holds the sheet in its rollers while it reads the last row.
- **FD-9 (beta): the help of “Turn FD-9 charts on screen” is correct again.** It said that the text on the sheet was printed turned round and that 180° made it readable. Now that everything is printed upright, the chart reads the right way up without turning it; the option is still there if you like to look at a tall sheet sideways.
- **A refused import says what to do when the patches were put in another order.** If a measurement's colours do not match the chart, ChromIQ refuses it, because it never guesses which reading belongs to which patch from the colours. When the reason is that another program reordered the patches for i1Profiler, the message now says so and suggests ChromIQ's own i1Profiler export instead: the normal export keeps the chart's order, and the turned export (Preferences, Beta) uses an order ChromIQ knows and maps back by itself. The message is now also shown in your language instead of always in English. Thanks to jctay on the printerknowledge forum.

### Fixed
- **ChromIQ's RGB patch set for i1Profiler (.pxf) is now a valid CxF3 file.** Every patch in the file refers to a colour specification called “Unknown”, but the RGB file never defined it, so the file failed a check against the official CxF3 schema, which other programs that read CxF files may apply. The definition is now written, exactly as X-Rite's own RGB patch sets and ChromIQ's CMYK files have it, in the normal and the shuffled copy. Thanks to jctay on the printerknowledge forum, who checked the file against the official schema.
- **Patch sets with values below 0 or above 100 are printed the way the profile sees them.** A patch set made by another program can hold, for example, a red of −23.14 or a value of 104. ArgyllCMS printed −23.14 % as a light shade (196 of 255) and 104 % as almost nothing (10 of 255), while the profile was built as if the patch held the value in the file. When you load such a patch set, ChromIQ now sets each of these values to the nearest one that can be printed, 0 or 100, in the run's own copy, and shows a window that lists every changed patch, for example “Patch 13: red −23.1373 → 0”. Your own file is never changed. The printed chart, the chart files, the exports and the profile then all agree. A measurement of a run made earlier with such a chart is checked against the printable values too, so a reading of 0 for a chart value of −23.14 is accepted. Thanks to jctay on the printerknowledge forum.
- **ChromIQ's CMYK patch sets for i1Profiler keep every value between 0 and 100**, like the RGB ones already did.

## v4.3.25

**For everyone updating from 4.3.24: a preset made for another instrument now switches the instrument when the CR30 is chosen, the website describes what ChromIQ does today, and the scanner and camera window says when it has changed the usage scenario for you. Most of this release is for the Konica Minolta FD-9 beta: tidier layout settings that look like every other instrument's, a check that the FD-9 can read every page, choices when a sheet seems turned round or is another page, the patch set editor for FD-9 charts, an optional clip border, and charts that can be shown turned on screen. Your charts, measurements and profiles do not change.**

**For everyone updating from 4.3.24: if you use the Konica Minolta FD-9 beta, Create Chart and the Measure tab now look and behave much more like they do for every other instrument, the FD-9 asks what to do when a sheet seems to be turned round or another page, and ChromIQ checks every FD-9 page before it saves a chart. A ColorMunki or other preset loaded while the CR30 (or the FD-9) is chosen now switches the instrument, whether FD-9 support is on or off. With FD-9 support off, nothing changes for the FD-9. Your charts, measurements and profiles do not change.**

### New
- **FD-9 (beta): when a sheet seems to be turned round, or to be another page of the chart, ChromIQ now asks what to do instead of stopping.** It works like the check for a strip read twice. The FD-9 waits while you choose: **“Measure page N again”** (the safe choice, and what closing the window does) sets the readings aside and asks for the page again; **“Save it turned round”** files every reading under the patch that was really under the FD-9's head; **“It was page M: save it as page M”** files the sheet as the page it really was, replacing that page's earlier readings, and then asks for the page that is still missing; **“Keep it as read”** (for another page: **“Keep it as page N”**) saves the readings as they are. A sheet is only refiled when all of its patches were measured in one go, so no reading can end up on the wrong patch. What happened to each page is noted in the measurement, and if you stop after a page was saved out of order, Resume still carries on. No new command is sent to the FD-9.
- **FD-9 (beta): ChromIQ checks every page before it saves a new FD-9 chart.** The FD-9 finds a sheet only by its four small black squares, so ChromIQ now runs the search for them from lessbones's FD-9 driver (the same find_marks and grid_rows the measurement uses) on every page, the way the FD-9 will scan it, at two scan sizes. If something ChromIQ prints (the small page number or the new clip border) would get in the way, the chart is not made, and a window says which of them is in the way and what you can do about it. The check takes a fraction of a second per page.
- **FD-9 (beta): FD-9 charts can be shown turned on screen.** An FD-9 chart is printed with its arrow at the top and its page number and clip border text turned round, so on screen those words were upside down. Preferences > Beta now has “Turn FD-9 charts on screen” under FD-9 support: Off (as before), 90°, 180° or 270°. At 180° the arrow points down and every word on the sheet reads the right way up, as when you hold the sheet to feed it. Only the picture in Create Chart and on the Measure tab turns: the margin guide lines, the live colours and the pointer stay on their own patches, “Measured from Preview” and the pointer's X and Y still describe the paper as printed, and the expected and measured halves of each patch stay where the label says. The chart files, the print and the measurement do not change, and every other chart is shown as before. The option is greyed while FD-9 support is off, and a change shows as soon as you press OK.
- **FD-9 (beta): an FD-9 clip border, off by default.** Like the other instruments, an FD-9 chart can now carry ChromIQ's clip border, with the Notes box as its default content (patch count, paper, date, page and lines to write on) or any other content you choose. It sits in the free space after the last row of patches, about 14 mm deep, and is turned round so that it reads the right way up when you hold the sheet by that end to feed it. Switch it on with “Clip border” in Manual. It stays off by default until lessbones has tested it on real sheets in his FD-9.

### Changed
- **FD-9 (beta): the long FD-9 note at the top of Manual's layout settings is gone.** No other instrument has one. Where the FD-9's own controls are (patch size and the two gaps, under “Expert Options”, in “Patches & spacers”) is now said in the tooltip of every greyed control and in the Instrument (i).
- **FD-9 (beta): every layout control the FD-9 does not use is now greyed, the text boxes too.** The strip and patch label patterns and the sheet text could still be typed into and did nothing; they are now greyed, the pattern boxes show the patterns an FD-9 chart really uses, and a pattern typed for another instrument no longer holds “Generate Chart” off for the FD-9. Everything comes back when you choose another instrument.
- **FD-9 (beta): the page number reads the same way as the clip border.** On a chart of several sheets, the small page number (“1/3”) stays at the top left and is now turned round like the clip border text, so both read the right way up from the end you hold. It is now printed in the same typeface as the clip border.
- **FD-9 (beta): the Measure tab looks like it does for other instruments.** The FD-9's options are now a “Measurement Options” group under the step heading, with the measurement condition as an ordinary row. The chartread options, which do not apply to the FD-9, are hidden rather than greyed, so there is only one “Resume” on screen. The preview is titled with the chart's name instead of a cache file name.
- **The website describes what ChromIQ does today.** The page at itsab1989.github.io/ChromIQ no longer says what was new in which version; it states what ChromIQ does, and links to this changelog once for the history. It now also describes the Konica Minolta FD-9 (beta) and ChromIQ's own profile engine (beta), printing on Windows without the driver, the red, yellow and green outlines while you measure, verifications judged against what your profile predicts, the macOS version ChromIQ needs and the Windows builds it comes in. Thanks to Knut for asking for this.
- **Build profile with scanner or camera: the window now says when it has changed the usage scenario for you.** If “A profile for my printer, measured with this scanner” was selected and you choose “A standard target I own”, ChromIQ has to move you to another scenario, because a printer profile cannot be made from a bought target. The note under the choices used to explain only why the printer scenario is greyed, so the change was easy to miss. It now says first that ChromIQ changed the scenario, from which one to which one, and why, and that to make a printer profile you choose “A chart I made in ChromIQ” and then the printer scenario again. When no scenario was changed, the note reads as before. Thanks to Knut for pointing this out.

### Fixed
- **FD-9 (beta): the patch set editor opens FD-9 charts.** It used to refuse them, saying it could not lay them out yet, but that was not true: the edited patch set goes back to Create Chart, which lays it out the FD-9's way. Thanks to Knut for finding this.
- **A preset made for another instrument now switches the instrument when the FD-9 or the CR30 is chosen.** Loading, for example, “★ ColorMunki · A4-2142p-7pages-…” in Manual while the FD-9 was chosen made an FD-9 chart with the preset's seven pages and showed helper-marker dashes in the preview. It now switches to the ColorMunki, as it always did from the i1Pro. An FD-9 chart never shows helper markers, and its greyed “Pages” box shows the chart's own page count. Thanks to Knut for the careful steps that showed it.
- **FD-9 (beta): the warning about the edge a printer cannot print is right for FD-9 charts.** It called the FD-9's small black squares “printed text” and suggested a setting the FD-9 does not use. It now says plainly that the FD-9 could not find the sheet if those squares were cut off, and suggests what works: another printer that prints closer to the edge, a larger sheet cut to size, or the printer's borderless setting if it prints at exactly 100 % (many enlarge the page a little, which would move the patches). If only the small page number or part of the FD-9 clip border would be cut off, it says so in its own words: the FD-9 does not need either of them, so the chart can be printed like that, and a printer that prints closer to the edge keeps them whole (the clip border can also be switched off).

## v4.3.24

**For everyone updating from 4.3.23: when you import an i1Profiler measurement, ChromIQ now preselects the measurement condition you chose in i1Profiler, and the colours it works out from spectra now match ArgyllCMS exactly, there and in a few other places (most noticeably in Build Profile with ChromIQ's own engine under fluorescent illuminants). The CR30 is listed simply as “CR30”, and the note about the edge a printer cannot print names the right printer with the system print dialog. If you use the Konica Minolta FD-9 beta, its charts can now span several sheets. Your charts, measurements and profiles do not change.**

### New
- **Konica Minolta FD-9 (beta), written and contributed by lessbones. Thank you!** These changes are for people who have turned on FD-9 support in Preferences > Beta; with it off, nothing about the FD-9 changes. This release brings his multi-page charts and the new reading order. **A chart can now span several sheets.** When a chart has more patches than one sheet holds, it is printed on several numbered sheets, and the FD-9 measures them one after the other into one measurement. Between sheets, the Measure tab tells you which sheet to insert next: take the measured sheet out, and as soon as the FD-9's paper sensor is clear it shows its insertion screen by itself, so normally there is no button to press. If that takes longer than a minute, the Measure tab says what you can do. If you stop part way, the sheets already measured are kept, and Resume carries on where you stopped, also on a later sheet. Charts made with earlier versions open and measure as before.
- **FD-9 (beta): ChromIQ checks that each sheet is the one it asked for.** The FD-9 finds a chart by four small squares that look the same from either end, so it cannot tell a sheet turned round, or another sheet of the same chart, from the right one. After each sheet ChromIQ now compares the readings with the colours the chart should have. When they clearly belong to another sheet, or to the sheet turned round, it says so, saves nothing from that sheet and tells you what to do. It stays quiet when it cannot tell, for example on a chart that is nearly all dark or all light, and then says so in the log, so please still check the page number printed on each sheet.
- **FD-9 (beta): colours are worked out exactly as ArgyllCMS works them out** from the 36 measured bands, like the i1Profiler imports and the CR30 (see the entry below about the colours worked out from spectra). A measurement you continue with Resume keeps the way it was started.
- **FD-9 (beta): the FD-9 now reads each row in alternating directions**, one row one way and the next row back, which saves travel. The live colours and the progress follow the patch actually being read, and the saved measurement keeps the chart's own order.
- **FD-9 (beta): the layout settings are now the ordinary ones.** The FD-9's own size window and the “Custom sheet…” button of 4.3.22 and 4.3.23 are gone. In Manual, the patch size and the two gaps are under “Expert Options”, in “Patches & spacers”: “Inter-patch gap” is the gap between the rows and “Strip gap” the gap between the columns, and each can now be set on its own. Any sheet the FD-9 can feed is Manual's “Custom…” paper. Guided uses the FD-9's layout defaults from Preferences > Chart Layout; if you have pressed “Save as Defaults” with the FD-9 chosen (also in 4.3.22 or 4.3.23), Guided keeps the FD-9 sizes you saved then, until you save again. Choosing the FD-9 always starts from the FD-9's own values (8 × 8 mm patches with 1 mm gaps unless you changed them), never from the previous instrument's, and the controls that do not apply to the FD-9 are greyed and show the values an FD-9 chart really uses.

### Changed
- **When a chart's pages cannot be drawn, a window now says why**, for every instrument, instead of one line in the log and an empty preview. It explains that a layout setting the paper or the instrument cannot take is the usual cause, names what was refused, and says what to change. When the pages of a chart that already exists (for example one put back with “Restore Used Chart”) cannot be drawn again, the window says that the chart itself is untouched and that only its printable pages are missing.
- **The CR30 is listed as “CR30”**, without the maker's name, like every other instrument in the lists (Create Chart, Preferences > Chart Layout and Tools > Read single patches). Its (i) still names the maker, and nothing about its charts or measurements changes.

### Fixed
- **With the system print dialog, the warning about the edge a printer does not print now names the right printer.** With “Use default macOS printer dialog” on (and on Windows with its print dialog), the Print Chart and Create Chart tabs could name a printer from ChromIQ's own printer list, which is hidden then and may be one you no longer print to. The warning is now about the printer you last printed to through the system dialog, and before your first print that way it is about your computer's default printer, which is the one the dialog opens on. Thanks to lessbones for the report.
- **When you import an i1Profiler measurement, ChromIQ now preselects the measurement condition you chose in i1Profiler.** An i1Profiler .mxf can hold every patch under M0, M1 and M2, and it also notes which of them was chosen in i1Profiler. ChromIQ could not read that note yet, so its window always started on M1. Now the condition you chose in i1Profiler is already selected, and the window says that this is where the choice comes from. You can still pick another condition before you import. If the file does not say, or names a condition it holds no readings for, ChromIQ starts on M1 as before (or on the first condition the file holds) and tells you why. Thanks to jctay on the printerknowledge forum, who saved the same measurement under each condition in i1Profiler and sent us the files, which is how we could tell which number stands for which condition.
- **i1Profiler files that hold only one or two of the measurement conditions import correctly under each of them.** A file with one condition is imported without a question and the log says which condition it was. A file with two offers only those two. The condition is written into the imported measurement as usual, so brightener (FWA) compensation and the merge and averaging checks treat it correctly. Checked with jctay's files, which hold every combination.
- **The colours ChromIQ works out from an imported i1Profiler measurement now match ArgyllCMS exactly.** ChromIQ turns the spectrum of each patch into XYZ itself, because ArgyllCMS cannot read i1Profiler's .mxf files. Until now it did that with a simpler shortcut, which came out about 0.05 dE (at most 0.1 dE) away from what ArgyllCMS would compute from the same spectra. That is far too small to see, but it meant that ChromIQ and ArgyllCMS did not agree on the very same measurement. ChromIQ now uses the same method as ArgyllCMS, and the two agree to within 0.0001 dE. This applies to new imports only: measurements you have already imported keep their numbers exactly as they are, and nothing in your projects is changed. Thanks again to jctay, whose own converter showed that a match this close was possible.
- **In three more places where ChromIQ works out colours from spectra, it now uses the same method as ArgyllCMS too.** Each of them had a shortcut of its own, and each is now within 0.0001 dE of ArgyllCMS:
  - **The Measurement info window, for a measurement that holds spectra but no colour values,** and its “paper white under other light” section. ChromIQ added up the spectrum only over the range the instrument measured (for example 380 to 730 nm) and left out the rest of the visible range. The colours it showed were about 0.3 dE (at most about 0.65 dE) away from the ones ArgyllCMS builds your profile from. Now they are the same numbers. Your files are not changed: ChromIQ only reads them.
  - **Build Profile with ChromIQ's own profile engine, wherever it works out colours from the spectra:** when you choose another illuminant or observer, when brightener (FWA) compensation is ticked, and in every build with the spectral model option. For daylight and tungsten light the difference was about 0.05 dE, but under the fluorescent lamps F5, F8 and F10 it was 6 to 7 dE on average and up to 14 dE, because their light has sharp peaks that a 10 nm sample misses. For the illuminant and the observer, ChromIQ's engine now uses the same colours ArgyllCMS's colprof would. Its brightener (FWA) compensation is still ChromIQ's own estimate of the brighteners' glow; only the last step, turning the corrected spectrum into colours, now follows ArgyllCMS, so with FWA ticked the engine and colprof can still differ a little.
  - **New CR30 measurements.** About 0.1 dE (at most 0.2 dE) closer to ArgyllCMS. Measurements you have already made keep their numbers.
  - **New FD-9 measurements (beta).** About 0.05 dE on average (at most about 0.35 dE) closer to ArgyllCMS. Measurements you have already made keep their numbers, and an FD-9 measurement you started before this update and continue with Resume after it is finished the way it was started, so all of its patches are worked out the same way.

  Where old and new numbers meet in one measurement, for example a CR30 chart you started before this update and continue after it, or an i1Profiler import from before this update merged or averaged with a new one, the two parts differ by at most about 0.2 dE, far less than one reading differs from the next. Nothing is recalculated, and a merged or averaged measurement no longer says it was computed by ArgyllCMS's method when only part of it was.
- **A clearer message when an i1Profiler file holds no readings for the condition that was asked for.** It said that the file “does not hold as many readings as patches”, which was not the problem. It now says which condition is missing, which conditions the file does hold, and what you can do: import the file again and pick one of them, or measure again in i1Profiler under the condition you need. You should only see this message if something other than ChromIQ's own condition window picked the condition.
- **An i1Profiler file with a broken spectrum is refused with an explanation.** If a patch's spectrum holds a value that is not a number, ChromIQ used to write “nan” into the imported measurement, which nothing can build a profile from. It now stops, names the patch and the value, and suggests measuring that patch again. A file whose spectra cover fewer than 4 wavelengths (i1Profiler writes 36) is refused in the same friendly way, because no colour can be worked out from so few.

## v4.3.23

**For everyone updating from 4.3.22: when you import an i1Profiler measurement, ChromIQ now asks which measurement condition (M0, M1 or M2) to use, keeps its spectra and records the condition, and brightener (FWA) compensation is only offered where it can work. Opening a project or picking another run no longer changes the stored settings of a run. Your charts, measurements and profiles do not change.**

### New
- **When an i1Profiler measurement (.mxf or .cxf) holds more than one measurement condition, ChromIQ now asks which one to import.** i1Profiler can save every patch three times: M0 (the light of the instrument's own lamp), M1 (light with a defined amount of ultraviolet, like D50 daylight, the ISO 13655 standard for papers with optical brighteners viewed in daylight) and M2 (ultraviolet cut, as if the paper had no brighteners). On a paper with brighteners they can differ by several ΔE. Until now ChromIQ took the M2 readings without asking and without saying so. A window now explains the three in plain words, says which condition i1Profiler's own setting names when the file says so clearly, and preselects M1 otherwise. It appears wherever ChromIQ converts such a file: the Measure tab's IMPORT, Build Profile, Tools ▸ Convert i1Profiler ▸ TI3, the calibration measurement, the Measurement Report and the scanner target. A file with only one condition is imported under it, and the log says which. The choice is written into the measurement, and the Measurement info window shows it. Thanks to jctay on printerknowledge, whose careful comparison of ChromIQ's import with his own converter found this.

### Fixed
- **FWA compensation is now greyed, with the reason, for measurements it cannot work with, instead of the profile build failing afterwards.** Brightener (FWA) compensation in Build Profile and Check & Refine needs three things: the spectrum of every patch, an instrument whose lamp ArgyllCMS knows, and readings taken under that lamp (M0). Until now ChromIQ offered it for every measurement, and a measurement without spectra (for example from a CR30), from an instrument ArgyllCMS has no FWA data for (such as the ColorMunki, whose LED gives off no ultraviolet, or the i1iSis), or measured under M1 or M2 only failed once colprof ran, with an error window. Now the option is greyed for those measurements, and its tooltip explains why and what you can do instead. Your setting is kept: the tick stays, so it comes back as soon as you load a measurement it works with, and nothing changes for measurements where FWA compensation already worked. Which instruments ArgyllCMS accepts was checked against ArgyllCMS itself: the i1Pro family, the SpectroScan, the Spectrolino and the DTP20, DTP22, DTP41 and DTP51.
- **Three small follow-ups to the FD-9 change in 4.3.22.** A verification of a profile built from an FD-9 measurement no longer says the profile was built with FWA compensation when the greyed box was still ticked, so it compares against the profile's own prediction again. The command box in Build Profile now judges FWA by the new measurement rather than by an older merged one, so it always shows what the build will run. And the FD-9 tooltip now says that M1 matches FWA compensation set to D50, and that the Measure tab measures with the FD-9 only with FD-9 support turned on in Preferences → Beta.
- **An i1Profiler measurement keeps its spectra when ChromIQ imports it.** ChromIQ worked out each patch's colour from the spectrum and then left the spectrum out, so the illuminant, observer and brightener options could not be used on it, and it could not be combined with a measurement made in ChromIQ. The spectra are now kept, with the wavelengths the file gives.
- **Brightener compensation (FWA) works with an imported i1Profiler measurement, and is switched off where it does not fit.** ChromIQ wrote i1Profiler's name for the instrument (for example "i1Pro 3"), which ArgyllCMS does not recognise, so FWA compensation stopped with "Unrecognised target instrument". The measurement now names the instrument the way ArgyllCMS does ("X-Rite i1 Pro 3"), and i1Profiler's own name is kept beside it. FWA compensation works out the brighteners' glow from the instrument's own lamp, so it only fits M0 readings: for M1 or M2 readings the option is now greyed in Build Profile and Check & Refine, with a tooltip that says why, and it is left out of the build or check (with a note in the log) even when a preset or a saved setting asks for it. Measurements imported with an earlier version keep working as before.
- **The Measurement info window shows when an imported i1Profiler measurement was measured.** The "Measured on" line was missing for these files.
- **The Measure tab's "Spectral filter type (-F)" ⓘ now says what really happens when the option is off.** It said that ChromIQ uses D50 (M1) by default. While it is off (the default), ChromIQ does not pass -F at all, so the instrument measures in its normal mode, which is M0 on the i1Pro family. Nothing about how ChromIQ measures has changed, only the explanation.
- **A measurement taken with "Spectral filter type (-F)" switched on now says which measurement condition it was taken under, and measurements of different conditions are no longer merged.** When you switch that option on in the Measure tab, ChromIQ now writes the condition into the measurement file once the measurement ends: None is M0, D50 is M1, UV Cut is M2 and Polarizing is M3 (D65 is not one of these conditions and is not written). Only the file's header gains a line; the readings themselves are not touched. With the option off, which is the default, nothing is written and nothing changes. Brightener compensation (FWA) then treats such an M1 or M2 measurement like an imported one: greyed, with the reason in its tooltip. ChromIQ-style refinement and Tools ▸ Merge measurements now refuse to combine two measurements that were taken under two different conditions: on a paper with optical brighteners the conditions can differ by several ΔE, so a profile built from both would fit neither. A window explains which condition each measurement has and what to do: measure again with the same condition, or import the i1Profiler .mxf again and choose the condition that matches. When one of the two does not say which condition it was taken under (for example because it was measured with ChromIQ 4.3.22 or older, which never wrote it down) and the other was taken under M1, M2 or M3, ChromIQ asks instead of refusing: merging is right only if both were measured with the same setting, so you choose "Merge them" or "Don't merge". "Don't merge" builds the profile from the new measurement only. Two measurements that name no condition, or one that names none and one taken under M0, are merged as before. Averaging follows the same rule, both after measuring a chart several times and in Tools ▸ Average measurements: reads of two different conditions are not averaged, and a read that does not say is asked about. The merged or averaged measurement keeps the condition all its measurements share. After "Merge them" or "Average them" it names the condition the other measurement names, because your answer says both were measured the same way, so FWA compensation stays greyed for M1 or M2 readings, whichever file comes first. And "Refine / resume" no longer mixes conditions: when the measurement you continue was taken under one condition and the Measure tab is now set to another (or the option is off), ChromIQ says so before anything starts, and tells you which setting brings it back. Continuing a measurement that does not say which condition it was taken under still works; the finished measurement then names none, and the log says why. The tooltip on the greyed FWA option of such a measurement now tells you to measure again with "Spectral filter type (-F)" set to None (M0), or switched off.
- **An i1Profiler .txt measurement says which condition it was exported under, when i1Profiler wrote it into the file.** i1Profiler's text export names the condition in its header (for example "Filter=UVcut" for M2), and ChromIQ now copies it into the imported measurement. When the file does not say, brightener compensation (FWA) is greyed for it, with a tooltip that explains why, because i1Profiler exports M1 and M2 readings as readily as M0. A measurement imported from i1Profiler by ChromIQ 4.3.22 or older now gets a tooltip that tells you to import the .mxf again, which also brings back the spectra and lets you choose the condition, instead of advice to measure with an i1Pro.
- **The Measurement Report keeps one i1Profiler .mxf added under two conditions as two measurements.** Adding the same .mxf again and choosing another condition was dropped without a word; both are now listed, each with its condition beside its name. And a chartread measurement with an i1Pro is no longer reported as taken with a different instrument from an i1Pro 3 import of the same chart, while an i1Pro 2 and an i1Pro 3 are still reported as two instruments.
- **Opening a project no longer changes the settings of the run you were on.** If you changed the layout in Create Chart (Manual), for example the paper, the margins or "Prioritise chart area", and had not pressed Generate Chart yet, and you then used Open Project, ChromIQ could store the layout of the chart it was opening as your own settings somewhere else. Opening the project you already had open on the same run did it as soon as you went to another tab, so the layout you had set up for that run was gone without a word, and the "ChromIQ layout engine" tick could change with it. Opening it while the Profile run box showed another run, or while Run type was Verification, did it at once to that run or to the run's verification settings. And opening a different project while the box showed run 1 gave run 1 of that other project the settings of its current run, even though you never selected it; importing a measurement into another project did the same, and could also take your Measure settings with it. This has been so since 4.1. Now an open first stores what you see for the run or verification you are leaving, exactly as changing the Profile run box does, and then writes nothing more there. Your own settings stay exactly where you made them. **And after every open, Create Chart shows the settings of the opened run's chart**, as it does when you pick a run in the Profile run box, so the settings you see belong to the chart in the preview and Generate Chart builds that chart again. Before, opening a project while nothing was open, while the box showed another run or Verification, or while another project was open, could show your stored Manual layout beside the preview of a chart made differently, without a warning; Generate Chart would then have built your stored layout, not the chart you saw. If you change something after opening, that change is stored, and only that. With Run type set to Calibration, an open shows the opened project's calibration chart and hands it to Print Chart and Measure, because Run type stays on Calibration; before, the current run's profiling chart could be shown, printed and measured while the box still read Calibration. Your charts, measurements and profiles do not change.
- **Picking another run no longer stores the chart's paper as the run's own.** After you changed the Profile run box (or opened a project), going to another tab and back to Create Chart, or entering Create Chart from Measure, could store the paper of the run's chart (for example A4) in place of the paper you had chosen for that run (for example Letter), although you never touched it. The Manual layout itself stayed yours; only the paper of the printtarg row changed. 4.3.22 did this too. Now the run keeps its own paper however often you move between tabs, Create Chart still shows the chart's paper with its preview, and a paper you choose yourself is stored as yours. That holds with the ChromIQ layout engine switched off too: the paper the hidden layout panel last showed no longer replaces the paper you set in the printtarg row when you come back to the run.

## v4.3.22

**For everyone updating from 4.3.21: ChromIQ can now measure with the Konica Minolta FD-9 automatic chart reader, as a beta option written and contributed by lessbones. It is off unless you turn it on in Preferences → Beta, and with it off ChromIQ works exactly as before. Your charts, measurements and profiles do not change.**

### New
- **Konica Minolta FD-9 support (beta), written and contributed by lessbones. Thank you!** A new option in Preferences → Beta, off by default. With it on (after a restart of ChromIQ), the FD-9, an automatic chart reader, is offered as "FD-9" in Create Chart (Guided and Manual), with its own sheet sizes (including A4 and Letter landscape), a "Custom sheet…" button and its own patch width, patch height and gap. The Measure tab then measures an FD-9 chart in the FD-9 itself, over your network, with ChromIQ's own driver: no Konica Minolta software is needed. Choose the measurement condition (M0, M1 or M2) beside it; its ⓘ explains which to pick for papers with optical brighteners. Limits of this first version: one sheet per chart, patches 6 to 30 mm, sheets 137 to 330 × 170 to 660 mm, an FD-9 whose measuring sensor reports the version 1.0.0.2 (checked before the FD-9 moves anything), tested on one FD-9 on macOS. Insert the sheet arrow first, printed side up: a sheet turned round or a different chart with the same grid is not detected, so check the measured colours against the expected ones. With the option off, ChromIQ works exactly as before; an FD-9 chart opened then is refused at Start with a window that says how to turn the support on. FWA compensation (-f) is not offered for FD-9 measurements yet, because ArgyllCMS does not know the FD-9's light and stops with an error: Build Profile and Check & Refine grey it out and say why, and choose M1 or M2 on the Measure tab instead to decide how the paper's brighteners are measured.
- **Preferences → Licences lists the licence files that come with ChromIQ,** each with a button that shows the file on your computer, so the terms of every part ChromIQ ships (ArgyllCMS, the FD-9 driver and the others) are one click away.
- **A guide for adding a measuring instrument to ChromIQ.** Anyone who owns an instrument ChromIQ does not support yet, and has got it talking to their computer, finds in `docs/adding_an_instrument.md` everything we learned while bringing in the CR30 and the FD-9: where an instrument has to be registered, how it goes behind a Beta option so nothing changes for anyone else, the texts, tests and checks a pull request needs, and a prompt to hand to an AI coding agent so it follows the same rules. AGENTS.md, CONTRIBUTING.md and the README point to it.

## v4.3.21

**For everyone updating from 4.3.20: the Build Profile tab can now show the ArgyllCMS commands ChromIQ runs, with one switch in Preferences to hide those boxes. With the beta option that lets i1Profiler measure a printed ChromIQ sheet, a measurement that i1Profiler spread over several pages is now brought in, as long as i1Profiler kept the columns the note names and every patch is in its place. Your charts, measurements and profiles do not change.**

### New
- **Build Profile shows the ArgyllCMS commands it runs.** Every module of the Build Profile tab now has a box, in the tab's cyan, with the exact command ChromIQ will run with the settings you have chosen: colprof in GUIDED and MANUAL, printcal in Create Calibration File and applycal in Apply Calibration (these two appear when calibration options are on). With ChromIQ-style refinement, the average command that merges in your pre-conditioning data is shown first, in the order the build runs them. The box follows every change you make, so it also shows which command-line option a setting stands for. The text can be selected and copied into a terminal: anything a terminal would misread, such as a name with a space, is already in quotes, and names in angle brackets, such as <measurement>, stand for files you have not chosen yet. When the ChromIQ profile engine (Preferences → Beta) builds the profile itself, the box says so instead of showing a command that is never run. This is the record of the commands sent to Argyll that ThrillaMozilla asked for on dpreview, as an example and a starting point for anyone who wants to change one little thing in a profile. Thank you!
- **Preferences → General → "Show the ArgyllCMS commands ChromIQ runs".** One switch for these boxes and the targen and printtarg boxes on Create Chart, on by default, so everything stays as it was plus the new boxes. Turn it off if you never use the commands: the boxes are hidden, with the short notes about the chart in them, and ChromIQ runs exactly the same commands either way. The Measure tab's box is not affected: it lists the options GUIDED leaves at their standard settings, which is help for that panel rather than a command.

### Fixed
- **A measurement of the turned i1Profiler chart is no longer refused just because i1Profiler cut the chart over several pages** (beta option, off unless you switch it on). When i1Profiler's paper size is smaller than the chart, it keeps the same columns and spreads the rows over several pages. ChromIQ refused such a measurement, and its message said that i1Profiler had numbered its rows page by page, starting again at row 1 on each page. That was wrong: i1Profiler carries on counting its rows from one page to the next (with 10 rows on a page, page 2 starts with row 11), so every row is still one strip of your sheet, and the list of rows in the chart's note still holds. ChromIQ now brings such an .mxf measurement in, and files it exactly as it files a measurement made on one page, after checking that every patch is in the place on the pages that the turned chart has for it. If any patch is somewhere else, or the file does not say where its patches were, the measurement is still refused, and the message now says exactly that. A different number of columns is refused as before. Step 5 of the note now says that the rows spread over several pages are fine too, and that you stop only when i1Profiler shows other columns or another patch width; the note's line for a chart of several sheets says the same. ChromIQ reads how many rows each page holds from the measurement itself, so it does not matter how i1Profiler shares the rows out. A chart too long for one i1Profiler page (at most 1270 mm tall) still gets no i1Profiler files; its note no longer says that pages could not match your sheet, only that i1Profiler has not yet been checked with a test-chart file that asks for a page that tall. (Reported on the forum by jctay, with both of his measurements of the same sheet and i1Profiler's screenshots, which made this easy to check. Thank you!)

## v4.3.20

**For everyone updating from 4.3.19: the patch set files ChromIQ writes for i1Profiler now carry exactly the colour values your printed chart carries. Your charts, measurements and profiles do not change.**

### Fixed
- **The i1Profiler .txt patch set no longer loads one step too dark for some patches.** ChromIQ wrote its colour values with decimals, for example 42.5 for a patch printed as 43 on a chart with 7 steps per colour. i1Profiler cuts off the decimals of such a value when it loads the file, so it kept 42 while the chart shows 43. Checked in i1Profiler 3.8.8: it kept 42.5 as 42, 84.9999 as 84 and 127.5 as 127. The .txt now holds the same whole numbers the printed chart holds, so there is nothing left to cut off. (Reported on the forum by jctay, thank you.)
- **The i1Profiler .pxf patch set and workflow file carry the printed value at 50 % and 90 % too.** They wrote 127 for a 50 % patch and 229 for a 90 % patch, where the chart printed by ChromIQ has 128 and 230, because of a rounding slip in the calculation. Every other value was already right. The turned i1Profiler export (beta option) uses the same files, so it is corrected too.
- **i1Profiler files you already have still work.** A measurement made in i1Profiler from an older .txt or .pxf still imports onto the right patches: the difference is one step out of 255, far less than the check that makes sure a measurement belongs to the chart allows. If you want i1Profiler to use exactly the printed values, write the patch set again with "Convert TI1 → i1Profiler" in the Tools menu, from the chart's .ti1 file, and load the new file in i1Profiler. CMYK .txt files keep their decimals, because i1Profiler keeps those as they are.

## v4.3.19

**For everyone updating from 4.3.18: the Create Chart log now warns about poor contrast between a patch and the spacer beside it only where that is really printed, names those strips, and is translated, like the rest of the layout engine's lines. With the beta option that lets i1Profiler measure a printed ChromIQ sheet, a measurement that i1Profiler laid out on another grid than the note names is now refused instead of being filed onto the wrong patches, and the i1Pro 2 file has now been checked in i1Profiler 3.8.6, the last version that supports that instrument, which the note now names. Your charts, presets, measurements and profiles do not change.**

### Fixed
- **The log note "low patch/spacer contrast" only appears where it is true.** Since 3.13 it appeared on most charts made with the ChromIQ layout engine, also with Spacers set to "Coloured" (the default) or "None", where it meant nothing: a coloured spacer is always chosen to stand out from both patches beside it, and with no spacers there is nothing between the patches at all (there it even named the strips where neighbouring patches differ the most). The note now only appears where a black or white spacer is really printed right beside a patch that looks almost the same: with Spacers set to "Black & white", where a very dark patch sits right next to a very light one, so the spacer between them looks almost like one of the two, and also where a strip starts or ends on a very dark patch next to the black spacer that "Edge spacers" prints at the end of a strip. It names the strips by their strip names, the letters ChromIQ prints above them when strip letters are on, explains what that means in plain words, says what to do if such a strip does not read cleanly, and is translated. A spacer you recoloured by hand is checked by its own colour, with Spacers set to "Coloured" or "Black & white" (with "None" no spacer is drawn, so there is nothing to check): if you chose black or white for it and it looks almost like a patch beside it, its strip is named; a colour other than black or white is not checked. Charts for the SpectroScan and the CR30, honeycomb charts included, never get the note: those instruments are put on each patch at its position and do not look for the edge between a patch and a spacer. Your charts themselves do not change.
- **Preferences > Chart Layout: the warnings about patches that are too small and about strip letters wider than a strip are translated.** The first one also says what really makes the patches larger now, for the way your chart is laid out. With "Prioritise chart area, then fit patches to it" it names the setting for the side that is too small, from the ones the calculation method shows: when the patches are too narrow, fewer "Strips (columns)" or a larger "Minimum patch width"; when they are too short, fewer "Patches per strip (rows)" or a larger "Minimum patch height"; and both when both sides are. On a honeycomb, whose height follows its width, it names the strips or the minimum width. With a patch size you typed in, it says to type a larger "Patch size", because "Patch scale" does not change a typed size. Otherwise it says to choose a larger "Patch scale". It used to say "reduce the scale", which makes the patches smaller still.
- **"Drawing the pages. This part runs in one go and cannot be stopped…" in the log is translated.** It was shown in English in every language.
- **The layout engine's other lines in the Create Chart log are translated, and the summary calls the seed "Seed", as the panel does.** "441 patches (21×21), 1 page, random start 1007764308" now reads "441 patches (21×21), 1 page, Seed: 1007764308" in your language, and so do the fill-up line, "building chart from the targen .ti1…" and the error line.
- **A measurement of the turned i1Profiler chart is refused when i1Profiler laid that chart out on another grid** (beta option, off unless you switch it on). If i1Profiler made a different grid from the one the chart's note names, for example 25 columns instead of 24, its rows did not line up with the strips on your sheet and the readings belong to other patches, but the import still said the file fitted, because i1Profiler writes the colours of its test-chart file into every measurement. An .mxf file records i1Profiler's grid and where it put each patch, so ChromIQ now compares them with the grid the note names. When they differ, nothing is filed, and the message says what happened and how to measure again. When i1Profiler kept the note's columns but cut the chart over several pages, the message says exactly that: i1Profiler then numbered its rows page by page, so the note's list of which row is which strip did not match what it showed you, and nothing in the file shows whether every row was still read on the right strip. Such a file is refused too, as step 5 of the note says. A CGATS text export does not record the grid and is checked as before. Nor does a measurement that an earlier ChromIQ already brought in and converted to a .ti3 file, so that one cannot be checked; its .mxf file can, when you import it again.
- **The i1Pro 2 file is now checked in i1Profiler, and the note and the option's help in Preferences say which i1Profiler you need for it** (beta option). Cell by cell in i1Profiler 3.8.6, the last version that supports the i1Pro 2, it lays out exactly like the printed sheet on A4, Letter, A4 landscape, 4 x 6 inch and 5 x 7 inch paper, and on A4 with 7 mm patches. Nobody has yet read such a sheet with a real instrument. You need i1Profiler 3.8.6 or older for the i1Pro 2, because X-Rite removed the i1Pro 2 from i1Profiler in version 3.8.7. i1Profiler 3.8.7 and newer open the i1Pro 2 file as a file for the i1Pro 3 family, without a warning, and lay it out on another grid, so its rows would not match your sheet. The note also says to leave i1Profiler's "Use legacy charts" setting off, for either instrument: with it on, i1Profiler 3.8.6 draws the i1Pro 2's older chart, with divider bars between the patches and a different grid, which does not match the sheet. The files ChromIQ writes ask for it off.
- **The i1Profiler workflow file writer places patches on several pages the way i1Profiler does.** Its option to write each patch's place filled one page after the other, while i1Profiler fills one grid column by column and then shares its rows out over the pages, so on a chart of more than one page most places were wrong (26 of 702 right on a three-page file). ChromIQ does not use that option for any file it writes, so no chart or file of yours was affected.

## v4.3.18

**For everyone updating from 4.3.17: Auto align in the scanner and camera tool now finds the patches of a ChromIQ chart that it used to miss, the "Advanced…" section there keeps the window's size, and a SpectroScan or CR30 chart laid out with "Prioritise chart area" no longer comes out shifted to the left. The beta option that lets i1Profiler measure a printed ChromIQ sheet now turns the sheet so that its clip border is at the top, and a chart on any paper size can qualify. With that option off, which is how it starts, nothing about your charts, presets, measurements or profiles changes because of it.**

### Changed (beta, off unless you switch it on)
- **The sheet is turned so that its clip border is at the top.** The wide clip border of an i1Pro chart is on the left of the upright sheet, so you now turn the printed sheet a quarter turn clockwise: the clip of the ruler's backing board then holds the paper by that border, strip A is the top row and the strip labels are on the right. If you put the clip border on the right in Create Chart, you turn the sheet anticlockwise instead, so that border is at the top too. A chart without a clip border is turned clockwise too. The note written with each chart says which way to turn it. Checked patch for patch in i1Profiler 3.8.8 with the i1Pro 3 file: one sheet 504 of 504, two sheets 1008 of 1008. The i1Pro 2 file follows the same rules, but it could not be opened in i1Profiler yet.
- **Any paper size and any number of patches per strip.** In 4.3.17 a chart qualified only when its strips nearly filled i1Profiler's 241.5 mm row, so Letter, A4 landscape and the small photo sizes never did. ChromIQ now sets the width of i1Profiler's page so that each i1Profiler row holds exactly one strip, whatever its length. The patches only have to be 7 to 25 mm long along the strip, for the i1Pro 2 and the i1Pro 3 alike, and every strip has to be full. This was compared cell by cell with i1Profiler 3.8.8's own chart on A4, Letter, A4 landscape, 4 x 6 inch and 5 x 7 inch paper, with patches from 7 to 25 mm long (the i1Pro 3 file); whatever the chart, check that i1Profiler shows exactly the grid the note names (step 5 of the note). That check matters most on small paper: the narrowest i1Profiler page proven so far is 168.4 mm wide (4 x 6 inch with 25 mm patches), and some charts get a narrower one, for example 162.25 mm for a postcard with 12.5 mm patches. A very large chart does not fit on one i1Profiler page, which is at most 1270 mm tall: that is more than about 150 strips when they are 8 mm wide, or about 100 when they are 12 mm wide. Such a chart gets the note, which says so and how to make one that fits.
- **The i1Pro 2 file is now written for patches from 7 mm long, as the i1Pro 3 file is.** 4.3.17 wrote it only for patches at least 10 mm long along the strip, so a chart with shorter patches, for example 8 x 8 mm, got the i1Pro 3 file alone. i1Profiler itself lets you make patches as short as 7 mm for the i1Pro 2, and pharmacist reports on the forum that such a chart reads fine with it, so ChromIQ now writes the i1Pro 2 file for every patch length from 7 to 25 mm too. As before, the i1Pro 2 file follows the same rules as the i1Pro 3 file, but it could not be opened in i1Profiler yet, so it has not been checked there.
- **Charts made with 4.3.17 keep working.** Their files were written for the anticlockwise turn and their note says so: turn those sheets the way their own note says. If ChromIQ writes the files of that same chart again, a measurement made with the older file is still put on the right patches, and the new note says that the files were written again, so you load the new file in i1Profiler and turn the sheet clockwise.
- **A chart without spacers is no longer refused for spacers it does not have.** 4.3.17 wrote no i1Profiler test-chart file for a chart with Spacers set to None whenever the box "Edge spacers (bracket each strip)" under Expert Options was still ticked, and its note said "the chart has spacers at the ends of its strips". That box is ticked by the built-in i1Pro presets, by every Guided chart and by charts and presets made from them, but with Spacers set to None it prints nothing: the sheet is exactly the same with it ticked or not. ChromIQ now asks the sheet itself, so such a chart gets its files. (Reported on the forum by pharmacist: 504 patches, 21 strips of 24, 8 x 10 mm.)
- **A "Prioritise chart area" chart is told why its strips are too long.** That layout stretches every strip over the whole height of the page. On A4 and Letter portrait that stays within one i1Profiler row, so such a chart qualifies (24 strips of 27 patches on A4 does, for the i1Pro 2 and the i1Pro 3), but on taller paper it does not (on A3 the strips are 363 mm long). Its note now says so once and names the setting to choose instead, "Prioritise patch size, then fit to page".
- **A measurement that fits the chart in more than one way is no longer guessed at.** On a chart that repeats its colours (every patch the same, for example), a measurement can fit the chart's patches in more than one order, and each order would put some readings on other patches. ChromIQ used to take the first order that fitted. It now refuses such a file, says why, and changes nothing; measure that sheet in ChromIQ instead. A measurement made in ChromIQ (or with ArgyllCMS chartread) says so in the file and is filed as before. Charts made with the option off are not affected.

### Fixed
- **"Edge spacers (bracket each strip)" under Expert Options is greyed only while ticking it cannot change your printed sheet**, which is on the i1Pro, i1Pro 3 Plus and ColorMunki (ChromIQ always brackets their strips anyway) and on a chart with no space between its patches; it stays available on the SpectroScan and the CR30 whenever there is space, also with Spacers set to None, its tooltip says why when it is greyed, and your tick is always kept.
- **The info text of "Edge spacers (bracket each strip)" now says what the box really does.** It used to say that ticking it does not reduce the patch count. It can: ticking it keeps one extra space, as wide as the space between two patches, before the first and after the last patch of every strip, so on the SpectroScan and the CR30 a strip can hold one patch fewer and a chart can need another page (for example 600 patches on a CR30 with a 1 mm gap and Spacers set to None: 21 instead of 22 patches per strip, and 3 pages instead of 2). The text now also says that the box only matters when there is space between the patches, and that ChromIQ always does this on the i1Pro, i1Pro 3 Plus and ColorMunki. Nothing about your charts changes.
- **The info button of "Straight strips" is hidden together with its box.** On every chart except a CR30 honeycomb the box is hidden, but its info button was left behind on its own, for example on a SpectroScan honeycomb.
- **Auto align in Tools ▸ Build profile with scanner or camera finds the patches of a ChromIQ chart even when its first guess lands beside them.** Every strip and every row of a ChromIQ chart is the same size, so the search could put its grid one, two or three whole strips to the side of the patches. Auto align then gave up and said the chart "looks the same whichever way round it is turned", which was not true and sent you to the Rotate button, which could not help (thank you, Knut). It now also tries the grid a few whole patches to each side and uses the one position where the colours match the chart. When no position matches, it now says so plainly and tells you how to place the four corners yourself, and when the colours match equally well in more than one place, for example on a chart whose colours repeat, it says that instead of guessing. On a dark scanner lid it also no longer refuses a grid that is on the right patches just because the lid shows around the edge of the sheet.
- **Auto align no longer places a grid turned a quarter that does not have the chart's shape.** When the chart chosen was not the one scanned, Auto align could still accept a grid turned a quarter turn and squeezed into the outline of the sheet, so that every patch was much taller or wider than on paper, whenever the colours of the two charts happened to line up that way (for example two smooth ramps running in different directions). The grid then sat many patches away from the real ones. Auto align now only turns a grid a quarter when it keeps the shape of the chart, so such a scan is refused with the advice to check the chart chosen. A chart turned on the glass is still found, and so is a square or nearly square chart, whichever way round it lies. 4.3.17 did the same.
- **A SpectroScan or CR30 chart made with "Prioritise chart area, then fit patches to it" no longer comes out with its patches shifted to the left.** While Create Chart is open, and while the window "Which presets can be used for verification" is open, ChromIQ works out in the background which presets can be used for verification. A chart made or previewed at that moment could come out with its whole block of patches about 3 mm further to the left than the same chart made a moment later. It happened only on the SpectroScan and the CR30, only with row indicators on beside a clip border that prints something (notes, text, branding or an image), and only where ChromIQ keeps the row indicators clear of the whole clip border so that the page does not lose patches. The number and the size of the patches were always right, and the TIFF, the .ti2 file and the scanner files of one chart always matched each other, so a chart that was printed and measured reads correctly. This had been so since 4.3.14.
- **Opening or closing "Advanced…" in the same window no longer changes the size of the window.** It used to shrink or grow the whole window. The settings column scrolls instead, and on a short window the log below it shows fewer lines while the section is open, so there is more room for the settings; the log gets its lines back when you close the section. You can still drag the top edge of the log to give it more or fewer lines while the section is open, and that split is kept until you close the window.

## v4.3.17

**For everyone updating from 4.3.16: this is a bug-fix release with one new beta option you can switch on if you want it. The ruler helper markers in the chart preview are single lines again, and charts laid out in i1Profiler are read again on the scanner path. With the new option off, which is how it starts, nothing about your charts, presets, measurements or profiles changes.**

### Fixed
- **The ruler helper markers in the chart preview are one clean line each again.** On a large screen, where the preview shows the sheet at about its real pixel size, each marker could look like a thick line with a thin one beside it (thank you, Knut). Only the preview was affected: the printed chart, the TIFF and the PDF always had one line per marker, and they are unchanged.
- **A chart laid out in i1Profiler is read again on the scanner path.** When you measure with a scanner and choose "Where the chart was laid out: In i1Profiler", ChromIQ refused a correct i1Profiler page whenever the patch set held pure white or pure black, which almost every patch set does. Wrong or shuffled pages are still refused.
- **Build Profile no longer leaves a temporary folder behind** each time you import a measurement file from i1Profiler.

### New (beta, off unless you switch it on)
- **One printed ChromIQ sheet that i1Profiler can measure (i1Pro 2 and i1Pro 3).** In Preferences, on the Beta tab, you can let ChromIQ also write an i1Profiler test-chart file for every chart that qualifies. You print the chart from ChromIQ as usual, turn the sheet a quarter turn, load that file in i1Profiler, measure it there, and import the measurement back into ChromIQ, where every reading lands on its own patch. The info icon next to the option and a short note in the run's exports folder explain exactly which charts qualify and every step. This is a beta: the layout was checked patch for patch in i1Profiler itself, but nobody has read such a sheet with a real instrument yet. Feedback is very welcome.

## v4.3.16

**For everyone updating from 4.3.15: this is a bug-fix release. Every file dialog now speaks your language, and long messages fit on your screen and are easier to read. Nothing about your charts, presets, measurements or profiles changes.**

### Fixed
- **Every file dialog is translated:** the window title and the list of file types ("ICC profiles", "Measurement files", "PDF" and so on) now appear in the language you chose, in every tab and in the patch set editor. Each dialog still lists exactly the same files as before.
- **A long message no longer runs off the bottom of the screen.** ChromIQ keeps the first part visible, puts the full text behind "Show Details", and keeps the window inside the screen. In 4.3.15 this went wrong in silence, so some long messages opened taller than the screen, and this now works for every message window in the app.
- **The check before a verification measurement fits small screens:** on a screen too small for it, its text now scrolls inside the window, with OK and "Do not show this again" always in reach. Before, it could run off the screen and showed raw formatting code under "Show Details". On a normal screen it looks exactly as before.
- **The window asking whether to use the new profile engine fits a 1280 x 775 screen.**

### Changed
- **Long messages are easier to read on macOS:** a message of six lines or more is shown in normal weight instead of entirely in bold. Short messages look exactly as before.

## v4.3.15

**For everyone updating from 4.3.14: the warnings about the strip letters at the top of the page now check exactly what is printed there, so letters placed between the ruler helper markers no longer get a warning they do not deserve, and the clip-border text is centred across its band like the logo. Your charts, presets and patches stay where they were.**

### Changed
- **The strip letters are checked against the real helper markers** (Knut). A letter now gets a warning only when its ink touches a dash, or the 1 mm of clear paper below it, or reaches the patches. Letters standing between the dashes are fine. New: a warning when the letters come closer to the paper edge than "T" under "Text distance from edge" allows. (New texts, shown and waiting for approval.)
- **The clip-border text and the ChromIQ wordmark are centred across the clip border**, between "Clip" and the border's inner edge, on one shared centre line (Knut, Basti's ruling). Only the clip-border content moves; strip letters, row labels and patches stay exactly where they were, on every chart and preset.
- **The hint that letters sit where your instrument reads is gone.** Letters in their normal centred place sit in that path too and never got it, so the hint was not consistent (Knut, Basti's ruling). The ⓘ beside "Label offset" still explains how far to move the letters to keep them out of the instrument's way.
- **Warnings that mean only the vertical offset now name it exactly:** "Y" next to "Label offset".

### Added
- **A warning when a line of the clip-border text does not fit across the clip border** at the size you typed: it says which line is cut, by how much, and how to fix it. (New texts, shown and waiting for approval.)

### Fixed
- **No more false "the strip letters reach 47.9 mm down the page" warning** with letters turned on their side (Knut). ChromIQ measured all the letters together as one long word.

## v4.3.14

**For everyone updating from 4.3.13: you can now use your instrument's button for more than reading. A double or triple press can take you back one strip or patch, forward one, or to the next unread one (i1Pro family and ColorMunki / i1Studio / ColorChecker Studio, off until you switch it on). The row labels can be turned like the strip letters, Preferences has a Printing tab, and ChromIQ tells you when a printer would leave part of your chart unprinted. Charts, presets and defaults you made before lay out exactly as they did.**

### Added
- **Instrument button shortcuts** (jctay, forum post 149841): in Preferences > Measurement, off by default. Choose what a double press and a triple press do: one strip / patch back, one forward, the next unread one, or pause / continue. They also work in the pause between pages. "Wait for further presses" sets how long ChromIQ waits for the next press (0.30 to 1.50 s), "Try it" shows how your presses are recognised, and "Measure my speed" works out a wait that suits you. A single press reads as before, and a real reading is never taken as a shortcut. (New texts, shown and waiting for approval.)
- **Create Chart > Manual: "Row indicators only" with its own Rotation** (0°, 90°, 180°, 270°), saved with your defaults, presets and charts. A turned label needs less width beside the patches.
- **Preferences > Printing**, a new tab between Measurement and Sounds, with every printing option that was on General.
- **A note when the printer would not print part of the chart** (jctay, forum post 149836): Create Chart and Print Chart say when helper markers or text fall into the edge your printer leaves unprinted, and how far to move them in. Nothing is blocked. You can set that edge per printer in Preferences > Printing, which helps with borderless printers that report none. (New texts, shown and waiting for approval.)

### Changed
- **New presets can use the free part of a clip border** for the row labels and strip letters (Knut, forum post 149832), and a clip border of 10 mm now means 10 mm. Charts, presets and defaults made before 4.3.14 keep their layout exactly; save a preset under a new name to give it the new layout. No layout ever ends up with fewer patches.
- **Label offset X:** a letter on or near the line between two strips no longer gets a hint (Knut).
- **Preferences > Measurement:** the small options come first, refinement and averaging have moved here from General, the misread checks sit in their own titled box with rounded corners, and the spacing is even.
- **A refinement-strips list is only ticked for the chart it was made for.**
- **The crash log keeps itself small**, and on Windows the log names the printer's own margins.

### Fixed
- **Guided refinement no longer jumps away or loops** when its list names a strip the chart does not have, and a click on the preview always takes over (jctay, forum post 149834).
- **A user preset picked after switching runs applies all of its label settings**, also in a verification run with "From Profile's Gamut".
- **The Create Chart rotation boxes show "270°" in full.**

## v4.3.13

**For everyone updating from 4.3.12: the strip letters can now be moved sideways as well as up and down, so you can move them out of the way of your instrument, for example together with a smaller letter size. Charts, defaults and presets you made before look and print exactly as they did.**

### Added
- **Create Chart > Manual > "Strip indicators only": "Label offset" has a second box, ↔ X, next to ↕ Y.** A positive value moves the strip letters to the right on the printed sheet, a negative value to the left, from −50 to +50 mm. The patches never move, and each strip's underline stays under its strip. The value is saved with Save as Defaults, in your presets and with the chart, and Preferences > Chart Layout has the same pair. Defaults, presets and charts from earlier versions start at 0, which is the old behaviour.
- **Hints while you move the letters sideways.** ChromIQ only stops the letters at the edge of what can be printed, and says so. When a letter stands nearer to the next strip than to its own, or sits where your instrument passes over a strip (i1Pro, i1Pro 3 Plus, ColorMunki / i1Studio / ColorChecker Studio), a hint under the preview says so and suggests a value that clears every strip. Nothing is ever blocked. (New texts, shown and waiting for approval.)

### Changed
- **Preferences > Chart Layout explains the strip label style correctly:** it is the starting point for new charts, and a chart or preset that has its own style keeps it. The group title now reads "Strip indicator style (starting point for new charts)".

### Fixed
- **"Label offset" is greyed out when "Strip indicators" is off**, like the underline next to it.

## v4.3.12

**For everyone updating from 4.3.11: a translation release. The whole Ukrainian translation was gone through, and texts in every language that named a menu, page or button that does not exist now name the real one. Standard buttons such as OK and Cancel are translated in every window, and numbers on screen use a decimal comma in the languages that write one. Your measurements, settings and presets are read and saved exactly as before.**

### Changed
- **Ukrainian: the whole translation was reviewed.** About half of the texts read better now: one word for each term throughout, natural Ukrainian instead of word-for-word English, and buttons and settings quoted exactly as they are labelled. The tooltips of the chart and profile settings were rewritten completely.
- **Every language: texts name the real menus, pages and buttons.** For example "Preferences → Instrument Margins" is now "Preferences → Instrument Limits", "Tools → Export for i1Profiler" is now "Tools → Convert TI1 → i1Profiler", "click Generate" is now "click Generate Chart", "click Print" names "Print All Pages" and "Print Current Page", and texts that sent you to "Settings" name the Preferences page.
- **Build Profile: the viewing-condition and rendering-intent lists are translated.** What ChromIQ passes to ArgyllCMS, and what your targets and presets save, is unchanged.
- **Numbers on screen use a decimal comma** in the languages that write one (for example "4,6 s"). Files ChromIQ writes and values passed to ArgyllCMS keep the point. The Measurement Report keeps its numbers as before.

### Fixed
- **Standard buttons are translated in every window**, among them OK, Cancel, Close, Save and Discard. Some showed in English, and in Norwegian the menu of a text field could be empty.
- **The "Empty run" button** reads as an action in Spanish, Dutch and Swedish.
- **Several help texts in Chinese, Dutch, Japanese and Polish** name a button or menu under its real label.

## v4.3.11

**For everyone updating from 4.3.10: a fix release. Russian, Ukrainian and Polish now count correctly for every number, the warning for a whole strip read one or two patches out says which way it slipped and names the patches, the windows at the end of a measurement explain every button by its real name, and greyed-out ticked boxes show their tick. Your measurements are read and saved exactly as before.**

### Changed
- **Russian, Ukrainian and Polish count correctly for every number.** These languages use three forms after a number (in Russian "21 патч", "22 патча", "25 патчей"), and ChromIQ knew only two, so counts like 21, 22 or 101 read wrongly in about 170 to 200 texts per language. They now use the right form everywhere. Other languages are unchanged.
- **The warning for a strip read one or two patches out of place, as a whole,** now says whether the reading started too early or too late, names the patches that hold the wrong readings and the patch that read the white paper, and gives the colour differences in ΔE00 like the rest of ChromIQ. Before, it showed the same text for both directions. The same goes for a strip filed back to front that also slipped: it says by how many patches. The buttons and what they do are unchanged. (New texts, shown and waiting for approval.)
- **The windows at the end of a measurement explain every button by the name it really has.** After re-reading strips or patches, "Re-measurement Complete" spoke of a "Build Profile" button the window does not have; it now explains "Go to Build Profile Tab →" (it saves and opens the tab; the profile is built there when you press Build Profile), "Close" and "Continue Measuring Manually". "All Strips Read", "All Patches Read" and "Calibration Measurement Complete" now explain "Close" too. (New texts, shown and waiting for approval.)
- **Two is "both", and one is "one".** Texts like "All 2 chart strips have been re-measured" now read "Both chart strips have been re-measured", in the re-read windows, the delete texts for verifications, Check & Refine, the noise texts and the import messages.
- **Create Chart: the paper "10 × 15 cm (100 × 150 mm)" lists the presets made for a custom 100 × 150 mm paper**, among them Knut's photo cards, when the list is filtered by paper size. They stay as they were saved and load exactly as before.
- **More texts are translated:** the chart editor's save summary and "Loaded …" note, the ArgyllCMS check in Preferences, the guided refinement lines in the log, every error when a scanner target cannot be made, and a few status messages showed in English in every language.

### Fixed
- **A greyed-out box that is ticked shows its tick**, everywhere in the app and in light, dark and neutral. Some showed no tick at all, so an option that was on looked off, and in dark mode and on the coloured tabs the greyed tick was very faint.
- **The Dutch slip texts** read "maar maar" and now read correctly.

## v4.3.10

**For everyone updating from 4.3.9: ChromIQ now notices when a strip was read one patch out of place, even only a few patches of it, and names that strip in the Measurement Report. Measuring can pause after each page so you can look it over. A chart a little too large for small photo paper prints at full size when only empty margin goes over the edge. And Check & Refine checks a profile against a verification print. One fix matters for everyone: a press of the instrument's button while the window at the end of a measurement is open no longer reads a strip or patch again behind that window.** The beta entry below has the first part of these changes.

### Added
- **Pause after each page** (jctay, forum post 149802): a new option in Preferences > Measurement, off by default. After the last strip of each page, and after the very last strip of the chart, ChromIQ waits so you can look the page over in the preview, read any strip again, and then go on. Press the button on your i1Pro or ColorMunki, or click Continue. That press only continues: it never starts a reading. A second option, on by default, shows a short note at the pause that says why nothing is moving and what to do next. (New texts, shown and waiting for approval.)
- **A warning for short slips of only two or three patches** at the start or end of a strip, or in the middle of it, in addition to the longer slips 4.3.10-beta.1 already caught. It uses the same switch, "Warn me if a strip looks misaligned". Tested on every real measurement we have and on about two million simulated strips: no false warnings on the real ones. (New texts, shown and waiting for approval.)
- **Create Chart: two new photo papers, "10 × 15 cm (100 × 150 mm)" and "Postcard (100 × 148 mm)"** (jctay, forum post 149803). Many printers sold for 4 × 6 in photos print exactly these sizes, not 102 × 152 mm. Charts and presets made before keep their paper as they were.
- **Preferences > Measurement: "Show the expected · measured label on the chart preview"**, on by default.

### Changed
- **A chart a little larger than the paper is printed at exactly 100 %, without a question, when only empty margin, the end of ArgyllCMS's small print line or the short ruler marks go over the edge** (jctay and Knut, forum posts 149803/149804). Patches, strip letters and numbers, and the white paper the instrument needs before and after each strip are never cut. If more would be cut, ChromIQ says what and why: through the macOS or Windows print dialog nothing is printed then; with ChromIQ's own printing you can still print it. ChromIQ never shrinks a chart. (New texts, shown and waiting for approval.)
- **The help card "Check a finished profile"** now includes checking the profile on the Check & Refine tab, re-reading the strips with the largest errors, starting every strip on the white paper rather than on its number, and making the report after re-reading (Knut). (New texts, shown and waiting for approval.)
- **ChromIQ's own limit sets judge grey balance a little differently, and the mid-tone ramps too** (Knut's proposal, approved by Basti). The average grey balance (ΔCh) limit is now 2.0 in ChromIQ default and 4.0 in Quick check (it was 1.5 and 3.0; ChromIQ tight stays at 1.0). The maximum is 1.5 in ChromIQ tight and 6.0 in Quick check (it was 2.0 and 7.0; ChromIQ default stays at 3.0). And "Maximum ΔL\*, single-colour ramps 30 % to 70 %", which no ChromIQ set judged before, now has a limit of 3.0 in ChromIQ default, 1.5 in ChromIQ tight and 6.0 in Quick check. The colour difference (ΔE00) limits, the ISO sets and the Custom ISO sets are unchanged. A report you saved keeps its limits and verdicts, and a limit you changed yourself in Preferences > Report limits keeps your number.
- **Evenness across the page is judged on more charts, small cards among them** (Basti's ruling, after jctay's 4 × 6 in card, forum post 149811). A page now counts for the evenness rows when its patches reach across at least 65 % of the paper's width and at least 65 % of its height. Before, the patches had to cover 60 % of the paper's area, and a small card lost too much of that to the instrument's fixed margins, although its patches were spread over the whole card. A chart that fills only half a page is still left out, and every built-in preset is decided exactly as before. A report you saved keeps its own note. (New texts, shown and waiting for approval.)
- **Names are shown exactly as you typed them.** The app's font turned an "x" between two digits into a multiplication sign, so a project called "Photo-4x6" showed as "Photo-4×6".
- **Measurement Report, overview:** the rows for white, black and the solid colours say what they are compared with, for example "Red ΔE00 (against the ideal colour)", so they are not mistaken for the much smaller "solid colours" figure further down. (New texts, shown and waiting for approval.)
- **The window that renames a project** has a title and text that say "project" where they mean the project, not "printer profile".
- **Windows: the crash log names the ChromIQ version and notes when ChromIQ was closed normally**, and the harmless messages that the Windows print dialog wrote into it are gone, so a real crash is easy to tell apart.

### Fixed
- **A press of the instrument's button behind the window at the end of a measurement reads nothing** (Basti's hand test with a ColorMunki). While "All Strips Read", "All Patches Read" or "Some patches are still not read" was open, the instrument was still waiting for a reading, so a press of its button, and a slide, read a strip (or, patch by patch, a patch) again that was already read, and replaced its good reading in your measurement file. 4.3.9 did this too. Now the reader waits without reading while that window is open, and a press does nothing. The window's buttons work as before: Go to Build Profile Tab, Finish and Close end the measurement, and Re-read Individual Strips, Re-read Patches and Keep measuring let you go on reading. On the same occasion the reader no longer moves on to the next strip, one that is already read, after the reading that completes the chart.
- **The arrow that shows which strip to read points at that strip on every chart.** On a chart of very light patches it pointed at the small print down the right edge of the page instead, and on a page with only one strip it covered that strip's letter. While measuring pauses after a page, no arrow is shown, because nothing is waiting to be read.
- **From Profile Gamut puts every grey step the profile can print on the chart again**, up to about one patch in eight, spread evenly from the darkest to the lightest grey the profile reaches (forum post 149811). Since 4.3.5, on a printer whose black is not a neutral grey, the chart had only a few grey steps, bunched in the light half, and the Measurement Report's grey rows could not be judged on it. Charts you have already made are not changed; make the chart again to get the new grey steps.
- **The Measurement Options keep their tick while a measurement runs.** "Refine / resume" and "Suppress warning messages" are locked during a reading, and they looked switched off although they were in use.
- **The Measure tab's fades are smooth.** The new note and the "expected · measured" label fade in and out evenly.

## v4.3.10-beta.1

**A strip that was read partly one patch out of place, or filed back to front, is now caught while you measure and named in the Measurement Report, Check & Refine works properly on a verification, and Knut's 300-patch photo card is a built-in preset.**

### Added
- **Create Chart: Knut's 300-patch chart for 10 × 15 cm photo paper as a built-in preset** (forum post 149787), under "More presets". Like the other built-ins it carries a certificate that shows which metrics a verification with it can give.
- **A warning when part of a strip was read one patch out of place** (forum post 149786). Sometimes the instrument counts one patch too many near the start of a strip and gets back in step further along, so only some of the readings land under the wrong patches. ChromIQ now notices this right after the strip, names the patches, and offers to read the strip again. The Measurement Report names such a strip as well. (New texts, shown and waiting for approval.)
- **A warning when a strip was probably filed back to front,** with its own question and its own paragraph in the Measurement Report. (New texts, shown and waiting for approval.)

### Changed
- **Check & Refine in Run type Verification checks the profile against the verification measurement** (Knut). The fields are filled with the selected dated verification and the run's own profile. The result window explains that this is a check against an independent print, and offers only what fits a verification: no pre-conditioning and no install. "Guide Me Through Re-reading These Strips" re-reads the flagged strips into the same dated verification, and the report is saved in that date's own reports folder. Check & Refine for profiling is unchanged. (New texts, shown and waiting for approval.)
- **On charts made with "Preserve Patch Order",** a strip has to be clearly out of place before ChromIQ asks, because neighbouring patches there are very alike. Measured on about 200,000 simulated strips: no false warnings.
- **The Create Chart presets' tooltip shows the real layout** of each built-in chart (for example "10 strips of 15 patches"), in your language. Before, it was wrong for almost every built-in chart.

### Fixed
- **Re-reading a verification walked through every strip** instead of only the ones the check listed, and the window afterwards offered to build a profile. It now goes to the listed strips only and offers Finish.

## v4.3.9

**For everyone updating from 4.3.8: the gamut comparison shows a smaller gamut inside a larger one, the instrument's "ready" beep is no longer swallowed by a sleeping USB speaker, and the patch set editor makes much better CMYK and multi-ink charts.**

### Added
- **Patch set editor, CMYK and CMYK + extra inks: a ready-made "Multi-ink, professional layout"** (#207). It builds a chart the way professional charts for printers with extra inks are built: most patches carry three or four inks, as the printer driver really prints colours, instead of every ink at once. Three new options can also be ticked on their own: more light steps in the single-ink ramps, ink pairs sampled as a small grid, and a gap fill with 3 to 4 inks per patch. They are off unless you or the ready-made layout switch them on. The RGB patch sets are not changed in any way. (New texts, shown and waiting for approval.)

### Changed
- **macOS: with "Wake the audio device before playing a sound" on, a measurement keeps the sound hardware awake** (Knut). A USB speaker, for example in a docking station, goes to sleep between sounds and then swallows the start of the next one, which is why the instrument's "ready" beep could not be heard and the "Patch read OK" tick was cut off. While a measurement is open, ChromIQ now plays an inaudible signal to the wired sound device, which stops when the measurement ends or the option is switched off. Bluetooth and AirPlay devices are never used for it. The option's help text explains this. (New text, shown and waiting for approval.)

### Fixed
- **Check & Refine, gamut comparison: a see-through profile A still hid profile B inside it** (Knut). B only appeared below about 10 % opacity of A. Now all of B is visible inside A at any opacity, in every view; after a re-run, B's opacity also matches its slider again.
- **Patch set editor, CMYK and CMYK + extra inks** (#207):
  - "Ensure unique colours" could switch on an ink a patch did not have and push a patch over the ink limit. It now only moves a patch along the inks it already has, inside the limit, and never moves single-ink ramp steps.
  - The grey rings made with a pre-conditioning profile could go over the ink limit.
  - Extra inks could be written in the order you added them instead of Argyll's ink order.
  - Below an ink limit of 300 %, the dark end of the neutral grey ramp piled up onto a few identical patches.
  - Charts saved before this version load and lay out exactly as saved.

## v4.3.8

**For everyone updating from 4.3.7: print settings belong to each run, Windows gets ChromIQ's own print route, the instrument's button can retry a failed strip, and a good strip reading is never lost when a swipe is recognised as another strip.** The details of each change are in the three beta entries below.

### Added
- **Press the instrument's button to retry a failed strip** (i1Pro, i1Pro 2, i1Pro 3, i1Pro 3 Plus, ColorMunki). In the Strip Read Failed window the first press works like Retry, the second press starts the scan as usual. Tested on a real ColorMunki.
- **Windows: ChromIQ's own print route** (#205), as on macOS: Preferences > "Use default Windows printer dialog" switched off sends a PostScript printer ChromIQ's own PostScript, so RGB, CMY, CMYK and multi-ink charts reach the printer unchanged.
- **Check & Refine, gamut comparison: profile A gets its own opacity and colour sliders,** so a smaller gamut inside a larger one becomes visible.
- **A warning before a profile or a calibration is built from a measurement with unread strips.** It names the missing strips and how many patches they hold. "Go back and measure" is the default; "Build anyway" builds as before. (New texts, shown and waiting for approval.)

### Changed
- **Every run keeps its own printer and print options** (#182), and a verification chart goes to a PostScript printer the same way as its profiling chart.
- **The Strip Read Failed window explains each kind of failure on its own**, including "Reading is too short" (the instrument stopped reading almost at once, for example a press without a swipe). Before, every failure was told to scan more slowly.
- **"Name the installed copy after the description" is on by default** for everyone who never changed it.
- **macOS: the log records where alert sounds play when a measurement starts.** The instrument's "ready" beep is the system alert sound. If System Settings > Sound > "Play sound effects through" points at the built-in speakers while you listen on headphones, you will not hear it.

### Fixed
- **"I read strip B" no longer throws away the good reading of the strip the swipe was filed under** (Knut). A swipe of strip U made while ChromIQ expected strip V overwrote V's earlier, good reading; after "I read strip U" V was left unread, and a profile could be built from fewer patches without a word. V now gets its earlier reading back.
- **Windows: a measurement could fail to save after a strip** when another program held the file for a moment. The save now replaces the file in one step and retries; if it still fails, the readings are kept in a safety copy that the next load uses, and the line under the chart says so.
- **A verification or Windows print dialog chart printed at the wrong size,** the paper chosen for a chart could be smaller than the chart, and charts with extra inks printed an ink in the wrong channel through ChromIQ's own PostScript.
- **The scan arrow under the last row was hidden behind the "expected / measured" label** (Knut).
- **An .icm profile was installed as .icc, and X.icc beside X.icm made two profiles of the same name.**
- **Did you know? On a Mac you can use the Mac's own Open and Save windows:** Preferences > Behaviour > "Use the operating system's file browser" (off by default; checked on macOS 27, also in full screen). The manual's FAQ Q.06 now describes it correctly.

## v4.3.8-beta.3

**The instrument's own button can retry a strip that failed, and the Strip Read Failed window now explains each kind of failure on its own.**

### Added
- **Press the instrument's button to retry a failed strip** (i1Pro, i1Pro 2, i1Pro 3, i1Pro 3 Plus and ColorMunki; idea from the printerknowledge.com forum). In the Strip Read Failed window, the first press works like the Retry button and gets the strip ready again; the second press starts the scan as usual. A press in the first moment after the window opens, in the Wrong Strip window or during a calibration is ignored. The window only mentions the button when the connected instrument has one. (New texts, shown and waiting for approval.)
- **Check & Refine, gamut comparison: profile A gets its own opacity and colour sliders.** The two rows, one for A and one for B, appear in the Combined view. A starts fully solid, so nothing changes until you move it; made see-through, a smaller gamut inside a larger one becomes visible. Save as Defaults keeps both rows. (New tooltips, shown and waiting for approval.)

### Changed
- **The Strip Read Failed window gives advice that fits the failure.** "Too many patches", "Not enough patches", "Reading is inconsistent", "Swipe didn't start and end on the media" and "too fast" each get their own explanation of what usually causes them and what to try; anything else gets a general text. Before, every failure was told to scan more slowly. The window is never cut off, also on small screens. (New texts, shown and waiting for approval.)
- **"Name the installed copy after the description" is on by default** for everyone who never changed it. Anyone who switched it off keeps it off.
- **macOS: the log records the system alert volume when a measurement starts.** The "ready to measure" beep is the system alert sound, so a muted alert volume silences it. This makes that visible in the log.

### Fixed
- **The scan arrow under the last row was hidden behind the "expected / measured" label** (Knut). The label is now see-through and the arrow shows through it; the label's text stays readable on top.
- **An .icm profile was installed as .icc** when the installed copy was named after its description. It now keeps its extension.
- **Installing X.icm while X.icc is installed (or the other way round) made two profiles with the same name.** It now asks with the same "already installed" window, and Replace leaves one. On Linux, where folders tell upper and lower case apart, a name that differs only in case is a different profile and is left alone.
- **Windows: a measurement could fail to save after a strip** when another program (for example the virus scanner) held the file for a moment, and nobody was told (forum report). The save now replaces the file in one step and tries again briefly; if it still fails, the readings are kept in a safety copy, the line under the chart turns into a warning until a save works again, and the next load or Start uses the safety copy. An old safety copy is never put back over newer readings: it is moved to the old/ folder. (New texts, shown and waiting for approval.)
- **Did you know? On a Mac you can use the Mac's own Open and Save windows.** Preferences > Behaviour > "Use the operating system's file browser" switches every open, save and choose-folder window in ChromIQ, the Tools menu included, to the familiar Finder windows with your Favourites, tags and search. It is off by default, because ChromIQ's own file browser adds shortcuts to the folders of the current job and a picture preview. The option has existed since 3.13; this beta checked it on macOS 27 across all of ChromIQ's file windows, also in full screen, where every window opened on top of ChromIQ.
- **Manual, FAQ Q.06:** the pink-screen answer now says what the app really does: ChromIQ's own file browser is the default, the Mac's own file window can be switched on in Preferences > Behaviour, and switched off again if the screen turns pink.
- **Windows test suite:** several tests that failed only on Windows pass there again (fonts on the offscreen platform, tool names with .exe, hyphenated line breaks, wrapped row labels).

## v4.3.8-beta.2

**Windows gets ChromIQ's own print route, and charts print at 100 % through the Windows print dialog.**

### Added
- **Windows: ChromIQ's own print route** (#205). Preferences has a new switch, "Use default Windows printer dialog" (on by default, as on macOS). Switched off, a PostScript printer gets ChromIQ's own PostScript directly through the Windows spooler, with the printer options you chose on the Print Chart tab, so RGB, CMY, CMYK and multi-ink charts reach the printer unchanged. A printer whose driver is not PostScript gets an RGB chart through the Windows print dialog and refuses a CMYK or multi-ink chart with an explanation. (New texts, shown and waiting for approval.)

### Fixed
- **Windows: the print dialog route printed no chart at 100 %** (#205). It scaled every chart into the printable area (an A4 chart on A4 at 93 %, an A5 chart enlarged to 136 %). The chart is now placed 1:1 and centred, turned when only that fits. A chart larger than the paper chosen in the dialog, or a CMYK or multi-ink chart that the dialog would turn into RGB without a word, is refused with an explanation instead of printed wrongly. (New texts, shown and waiting for approval.)
- **Windows: when Windows 11's print dialog comes back with another printer than the one ChromIQ handed it, ChromIQ asks before printing** (#205). Cancel is the default. (New text, shown and waiting for approval.)
- **A chart with extra inks (for example CMY plus orange) printed its extra ink in the wrong channel through ChromIQ's own PostScript** (macOS direct route, and the new Windows route). The orange patch landed on the black ink, and a six-ink chart ended the job with an error. Every ink now lands on its own channel at its own value. Gray, RGB and CMYK charts are printed byte for byte as before.
- **The option rows of the previous printer no longer stay drawn over the next printer's** while a confirmation window is open (every platform).
- **Windows: finished test and tool folders in the temp folder are cleaned up again.** Windows reported every finished process as still running, so they were never removed.

## v4.3.8-beta.1

**Print settings belong to each run, and a verification chart is printed the same way as its profiling chart.**

### Changed
- **Every run keeps its own printer and print options** (#182, Knut). The printer and every option row on the Print Chart tab (Page Size, Media Type, Paper Source, Quality and the other driver rows) used to be shared: the run you set last decided what every run showed and printed with, and after a restart every run fell back to the saved defaults. Now each run keeps its own, when you switch back and forth between runs and after a restart. A new run starts from the run you were on (a refined run from its parent), the calibration keeps its own settings and never passes them on, and a verification chart prints with its run's settings unless you change them there. Older runs open on your saved defaults until you set something on them, and just looking at a run stores nothing. On the macOS print dialog route, the paper, media and quality you choose inside that dialog are still remembered by macOS itself. Basti approved the rule.
- **A verification chart goes to a PostScript printer the same way as its profiling chart** (#182, Knut). A profile describes the printer as its chart was printed: through the macOS print dialog, where a PostScript printer may adjust the colours itself, or through ChromIQ's own printing, which sends the colours unchanged. A verification chart printed the other way measured far worse than the profile really is. Every print record now says how the chart was sent, to which printer, how the colours went to a PostScript printer and with which ChromIQ version, and a verification chart follows the way its profiling chart went. Basti approved the rules.
- **A run whose profiling chart was printed before ChromIQ 4.3.5 asks before its verification chart goes to a PostScript printer by ChromIQ's own printing.** Those versions did not record how a chart was sent, so a window explains both cases: "Print anyway" if the profiling chart went through ChromIQ's own printing, or "Use the print dialog" to print this verification chart through the macOS print dialog, letting the printer adjust the colours as Preview does. Cancel is the default and sends nothing. (New text, approved by Basti.)

### Fixed
- **The paper chosen for a chart is never smaller than the chart.** With Page Size at "Printer Default", a chart made outside ChromIQ could get a paper smaller than the chart, for example 7.75x10.75 for an A4 chart on an HP printer, and about 12 mm of the chart was cut off without a warning. ChromIQ now only picks a paper the chart fits on. Charts made by ChromIQ get the same paper as before.
- **Close Project no longer writes one run's print settings into another run.**

## v4.3.7

**A Windows fix: no more flashing command windows.**

### Fixed

- **Windows: command windows flashed open for a moment while ChromIQ worked** (forum report). Right after choosing Run type Verification, and in several other places (From Profile Gamut, Build Profile, the quality check, starting a measurement, the ArgyllCMS test in Preferences, the 3D patch distribution), every ArgyllCMS tool ChromIQ started opened its own black console window for a split second, up to dozens in a row. ChromIQ now starts these tools without a window, as it already did for the tools whose output it shows in the log. Everything works as before.

## v4.3.6

**A Windows fix for verification and From Profile Gamut charts.** On Windows, ArgyllCMS saves a profile with the ending .icm instead of .icc, and parts of ChromIQ only looked for .icc.

### Fixed

- **Windows: a run whose profile was saved as .icm was treated as having no profile** (forum report). Choosing Run type Verification refused every measurement with "This run has no profile to verify yet", and From Profile Gamut refused the run, although the profile had been built. ChromIQ now finds the run's profile whether it ends in .icc or .icm (the newer one when both exist), for verification, From Profile Gamut, rebuilding a profile and keeping the earlier one, and ChromIQ's own profile engine.
- **A chart whose name ends in digits could be confused with one of its page files.** A leftover page file such as `<name>_01` no longer stands in for a multi-page chart that has its own chart file, which on Windows filled the log with "could not stamp chart meta.json" warnings.

## v4.3.5

**Fixes and refinements from Knut's tests of 4.3.4 and from the forum.** Measuring is more careful about misreads: "I read strip B" files the reading as strip B, every square of a chart counts, similar patches can confirm either check, and a new safety net warns when a strip was read one patch out. Check & Refine counts every patch and guides you patch by patch. On a PostScript printer you choose once per project how the chart's colours go to the printer, verification charts print through the profile by default, and From Profile Gamut charts are spread evenly over everything your printer can print. ChromIQ no longer hangs after choosing a verification run, the downloaded disk image opens again on every Mac, and Windows imports i1Profiler files on the Measure tab again.

### Changed

- **Measuring: "I read strip B" files the reading as strip B** (#182). When "Was a strip read twice?" asks about a reading filed under the strip that was due (say C) and you answer I read strip B, ChromIQ's measuring engine moves the reading onto strip B, spectral values included, and the outlines, the patch cards and the saved measurement all have it as B; a strip B swiped backwards lands the right way round. The reader stays on C, which still has to be read. If the reading cannot be moved, it is set aside as after "Re-read", the reader goes back to strip C, and the closing summary says "not moved to B, so not used".
- **Measuring: every square of a chart counts, the fill-up squares too** (#182). A measurement is complete only when every square has a reading, and every count you see (the progress, "All Strips Read" and "All Patches Read", Start Measurement, Build Profile and both import doors) counts the same way, with ChromIQ's engine and with ArgyllCMS's chartread, strip by strip or patch by patch, on a resume, and on verification and calibration charts.
- **Measuring: similar patches can confirm a patch for each of the two checks** (#182). A patch is outlined because it is too far from its expected colour or because it stands out from the patches nearest to it in colour. Each reason is judged on its own and can be confirmed by the patch's own re-read or by similar patches read in other strips; the outline is red if either is still red, yellow if either is confirmed, green if a re-read corrected it. The patch card says which check is confirmed and by which patches.
- **Measuring: "Warn me if a strip looks misaligned" is on by default and works on real prints** (#210). It checks after each strip whether every reading was filed one patch out, also for a strip swiped from the far end. Tested on 192 real strips from three instruments, it found the three misread strips of the forum report and none of the good ones. A reading from a strip it flags never confirms a patch, also after the measurement is closed and resumed.
- **Measuring: thresholds are compared and shown with two decimals**: at a limit of 5.00, ΔE 5.00 is not red and 5.01 is (#182).
- **Measuring: the patch cards are in plain words**: each line says first what it means, then the numbers with their unit, the difference between the expected and the measured colour has its own section, and a long card gets wider instead of taller so it fits on a small screen (#182).
- **Measuring: the Calibration Complete window of a CR30 or a ColorMunki / i1Studio says to lay the chart on a white, even surface**, because these instruments have no reading board (#182).
- **Check & Refine: guided refinement in patch-by-patch mode visits only the patches above the limit** (#211), and after a refinement ChromIQ says to build the profile and run "Analyse Profile Quality" again before judging the quality.
- **Measurement Report: choosing "Validation print check (ISO 12647-8)" or "Contract proof check (ISO 12647-7)" selects that standard's limit set** in "Judged against" (#182).
- **Printing: on a PostScript printer the macOS print dialog sends the chart the way you choose, once per project.** The first time a chart of the project goes to a PostScript printer, ChromIQ asks after you click Print: "Send the colours unchanged (like Photoshop)", the default, where the chart reaches the printer as its own RGB, or "Let the printer adjust the colours (like Preview)", as 4.3.4 sent it. The answer is kept for the calibration, every run and their verifications; a run can have its own choice under "Colours to the printer" on the Print Chart tab. Switching "Use default macOS printer dialog" in Preferences asks again.
- **Printing: a verification chart from a preset or Manual prints through the run's profile by default** (#182), and the Print Chart tab says how to use the macOS print dialog for it.
- **Printing: six help cards explain how to print the chart, and why, in folded notes** (#182).
- **Chart layout: From Profile Gamut charts are spread evenly over everything your printer can print** (#182). The spacing follows the number of colours, grey steps run from black to white, and the colours are chosen from beyond sRGB and Adobe RGB too, so wide-gamut printers are tested in their strongest colours. The first click no longer freezes the window, and a run with no finished profile says so. Charts you already made stay as they are.
- **Chart layout: Show patch distribution (3D) can show the chart as colours through the profile**, inside a shaded skin of everything the profile can print, with a key above the plot (#182).
- **Chart layout: the i1Pro built-in presets follow Knut's review** (margins, ruler marks, names with their patch set), and there is a new "i1Pro · Letter-324p-1page-Portrait-w15.0mm-Uniform 6x6x6-Full Page" preset (#182).
- **Install Profile asks before it replaces an installed profile of the same name** and lets you give the installed copy another name; with "Name the installed copy after the description" ticked, it follows the description as it reads when you click Install (#182).

### Fixed

- **ChromIQ could hang for good after you chose Verification as the run type or switched runs in a verification** (#182, macOS 14). It no longer does.
- **Measuring with ArgyllCMS's chartread counted strips as patches**, and a resumed measurement never announced that it was complete.
- **"Discard and stop" kept the readings of the session** in some cases; the earlier measurement is now put back and the session's file moved to an old/ folder, never deleted.
- **A patch the neighbour check had made red did not turn green after a re-read that cleared it** (#182).
- **A verification stopped part way looked finished**, and after "All Strips Read" and a re-read the reader stayed on the strip just read (#182).
- **Check & Refine counted a measurement whose patches share their names as far fewer patches** (#211), for example "2 of 420" for 1,680 readings of an i1Profiler measurement of four pages. Every patch now counts, and shares are shown with one decimal (0.3% instead of 0%).
- **Check & Refine: Refine / resume on a measurement made with another program lost the new readings** (#211). ChromIQ now checks first that every reading sits where this chart prints that patch, and when it does not, stops before anything is changed and explains what you can do.
- **Measurement Report: "Restore chart used" followed by a redraw lost two of the chart's files**, so a verification showed no figures (#182). The report also warns when its paper white is not a reading of the paper (#210).
- **Printing: a PostScript printer received the chart colour-managed through the macOS print dialog**; it now gets the chart as its own RGB unless you choose otherwise (see Changed). A profile made from such a chart with 4.3.4 or earlier should have its profiling chart printed again.
- **Printing: charts that are not RGB** (CMY, CMY + orange, five to seven inks) print with their own inks named, a CMY + orange chart no longer prints its orange as black, and a paper the PostScript printer does not offer is refused instead of printed on another size.
- **Printing: a chart sent through the macOS print dialog to a printer whose driver takes CMYK** no longer depends on the profile set in ColorSync Utility.
- **Chart layout: "By columns / rows" could print fewer patches per strip than asked** (#182), also on an X-Rite DTP51, and a grid that cannot fit now says so in red.
- **Chart layout: Create Chart scrolls on a short window** (1280 x 800) instead of squeezing its fields over one another, and Show patch distribution (3D) opens inside the screen.
- **The downloaded disk image (DMG) could be refused by macOS with only "Move to Trash" offered** (forum report). Homebrew installs were not affected.
- **Windows: importing an i1Profiler .txt on the Measure tab said txt2ti3 could not be found** (#209), and the same was true wherever ChromIQ looked for an ArgyllCMS program itself. Build Profile with Run type Calibration now loads an i1Profiler measurement directly.
- **Windows and Linux: the Licences page now shows the third-party notices.**
- **Translations: the reasons a file could not be converted or read are in all 13 languages**, counts of patches read correctly in Russian, Ukrainian and Polish, and several Russian and Ukrainian sentences now put the run name in the right case.

## v4.3.5-beta.9

### Changed

- **A red outline's card asks you to read the patch again only once** (#182). When a patch is red for both checks, or red by the neighbour check while similar patches already confirm its large difference, the card said "Read patch … again to find out." twice: once in the neighbour check's lines and once at its end. It now says it once, at the end; the neighbour check's lines keep "Similar patches read in other strips that stand out in the same way can also confirm patch …." Basti agreed to the change.
- **Two approvals are recorded**: "Measuring with ArgyllCMS instead" and "The converted measurement could not be saved" (Knut, 2026-10-15).
- **Plainer and more complete wording in several texts** (text review of beta 9; all shown and waiting for approval). The window that stops Refine / resume on a measurement made with another program now says the readings "do not sit where this chart prints their patch". The paper white warning in the Measurement Report gives its unit ("8.4 L* lighter"). The help on "Warn me if a strip looks misaligned" says in plain words when it speaks up, that the readings of a strip it flags never turn a patch yellow, also after a resume, and that it works only with ChromIQ's own measuring engine. A red card names the patch ("can also confirm patch A1") instead of "it", and the log of guided refinement patch by patch says "patches above the limit" instead of "target patches".

### Fixed

- **The quality check counted a measurement whose patches share their names as far fewer patches** (#211). A measurement converted from i1Profiler can name its patches A1 to T21 on each of four pages. Check & Refine kept one patch per name, so the Profile Quality window said "2 of 420 patches above your tolerance" for 1,680 readings. Every patch the check measured now counts, two patches with the same name are never merged, and a measurement without patch names is counted too.
- **A reading from a strip the misalignment check flagged could still confirm a patch after the measurement was closed** (#210). Inside a measurement such a reading never confirms anything, but once it ended nothing remembered where the reading came from, so carrying on later with the same colour turned the patch yellow. The measurement's memory file now keeps which readings came from a flagged strip, and reopening or resuming treats them exactly as during the measurement.
- **"I read strip B": the closing summary no longer says "counted as B" when the reading was never moved** (#182). After you answer "Was a strip read twice?" with "I read strip B", ChromIQ's engine moves that reading onto strip B. If the move does not happen (an older engine that cannot move readings, the engine refuses the move, or the move is still waiting for the engine), the reading is set aside instead, as after "Re-read". The All Strips Read summary still said "C (like B, counted as B)" in those cases. It now says "C (like B, not moved to B, so not used)". (New text, shown and waiting for approval.)
- **"I read strip B" now puts a backwards swipe of strip B on B the right way round** (#182). The engine decides the direction of a swipe for the strip the reader is on. On a chart in fixed order whose strip reads the same from both ends, it did not check for a backwards swipe, so strip B read backwards there was moved onto B back to front: each of B's patches got another patch's colour, and the saved measurement kept it. The engine now checks the direction again against strip B when it moves the reading. On randomised charts, and on every other strip tested, the reading already landed the right way round.
- **Two small leftovers in the code were tidied up.** The selection bar at the top had two versions each of its "window resized" and "shown" steps, and only the second of each ran. Both are now combined, so the bar fits its boxes every time it is shown and re-pins its row when the width changes. Nothing changes on screen: the row stayed in place at every window width tested, before and after. A new check makes sure a step can never be defined twice again.

## v4.3.5-beta.8

### Changed

- **Every square of a chart counts, the fill-up squares too** (#182, Knut's ruling). On a chart made by ChromIQ's layout engine the squares that fill up the last strip are read and saved like every other patch, and a measurement is complete only when all of them have a reading. Until now they were left out of the count, so a measurement could be called complete with squares unread, and "390 of 390" could stand beside a sheet of 400 squares. Every count you see (the progress, "All Strips Read" and "All Patches Read", the Start Measurement message, the Build Profile tab and both import doors) now counts every square, with ChromIQ's engine and with ArgyllCMS's chartread, strip by strip and patch by patch, on a resume, and on verification and calibration charts. If you would rather not read fill-up squares, design the patch set so that it fills the chart exactly.
- **Similar patches can confirm a patch for each of the two checks** (#182, Knut confirmed the rule). The Measure tab outlines a patch for two reasons: it is further from its expected colour than the patch error limit allows, or it stands out from the patches nearest to it in colour (the neighbour check). Each reason is now judged on its own, and each can be confirmed by the patch's own re-read or by similar patches: patches of the same colour range, read in another strip, whose expected colours are within the Colour-neighbour radius and whose errors point the same way within the Same-reading tolerance. Until now similar patches could only confirm the patch error limit, and only under a fixed rule. The outline then combines the two: red if either check is still red, otherwise yellow if either is confirmed, otherwise green if a re-read corrected it. The patch card says which check is confirmed and by which patches. (The card texts are new, shown and waiting for approval.)
- **"Warn me if a strip looks misaligned" is now on by default, and it works on real prints** (#210). This safety net checks after each strip whether the instrument locked on a patch too early or too late, so that every reading in the strip was filed one place out. It compared the strip with the chart's design colours so strictly that no real print could ever pass, so it never warned: on the forum report's SELPHY chart two strips were read one patch out and nothing was said. It now judges against what a real print reaches, also looks for a strip swiped from the far end, and was tested on 192 real strips from three instruments: it reported the three misread strips of #210 and none of the 189 good ones, and it reported all 175 good strips when they were shifted by one patch on purpose. An "off" stored by an earlier version was only the old default, so it is turned on once; if you switch it off after updating, it stays off.
- **Guided refinement in patch-by-patch mode goes patch by patch** (#211). With patch by patch selected, "Guide Me Through Refinement" now takes you only to the patches the quality check found above the limit, in chart order, instead of every patch of the strips they are in. The log names and counts each patch, and the closing window counts patches. Strip mode is unchanged. A refinement list saved by an older ChromIQ names only strips, so every patch of those strips is visited and the log says so.

### Fixed

- **A strip the misalignment check flags never confirms anything** (#210). On the forum user's chart, strips read one patch out were read again, slipped the same way again, and the Measure tab marked their patches as confirmed (yellow), because the second reading agreed with the first. A reading from a strip the safety net flags is now never treated as a re-read: it does not confirm an earlier reading, a later reading is never compared with it (so reading the strip correctly afterwards does not confirm against the slipped reading either), it is never a similar patch for another patch, it is never confirmed by similar patches or a learned colour range, and it never turns a patch green. Reading a patch twice with the same result in strips the check did not flag still confirms it, as before.
- **The Measurement Report warns when its paper white is not a reading of the paper** (#210). When another patch of the same measurement is more than 8 L* lighter than the patch printed with no ink, the detailed data says so under "Paper white and darkest black": which patch, its values, the lighter patch, and why that cannot be bare paper (a slipped reading, a strip read in the wrong place, or a chart printed with colour management). Ink only darkens paper, so cream and coloured papers do not trigger it. The report is still worked out with that paper white. (New text, shown and waiting for approval.)
- **Refine / resume on a measurement made with another program lost the new readings** (#211). A measurement converted from i1Profiler names its patches by i1Profiler's own sheet (A1 to T21 on every page), and both ChromIQ's engine and ArgyllCMS's chartread put a resumed reading back by that name alone. A guided refinement then put the old readings on the wrong patches of ChromIQ's chart and dropped most of them, and ChromIQ's safety check put the old measurement back, together with the patches just read. ChromIQ now checks before measuring that every reading of the measurement sits where this run's chart prints that patch, and when it does not, it stops before anything is measured or changed and explains why and what you can do: build the profile from the measurement as it is, re-read patches in the program that printed the sheet and import again, or print ChromIQ's chart and measure it from the start. (New text, shown and waiting for approval.)
- **After a refinement, nothing said that the profile had not changed** (#211). Re-reading patches of a finished measurement replaces readings, so after "Save and stop" ChromIQ said nothing at all, and "Re-measurement Complete" offered Build Profile without saying that the checked profile is still the old one. Both now say: build the profile again, then run "Analyse Profile Quality" again, and judge the quality after both. (New text, shown and waiting for approval.)
- **With ChromIQ's own measuring engine, a resumed measurement could count as complete while patches were missing, and then never announced that it was finished.** Completeness is now judged by which squares of the chart have a reading. Re-reading one strip of a finished chart stays silent as before.
- **The help on red, yellow and green outlines describes the new rules.** The Measure tab's help and Preferences still described similar patches by the old rule (expected colours less than ΔE 6 apart), and the neighbour check's help still said that only the patch's own re-read could confirm it. Both now describe the rule above, and say that a reading from a strip the misalignment check flagged does not end an earlier confirmation. (Changed text, shown and waiting for approval.)
- **Guided refinement patch by patch could get stuck asking for a patch the chart does not have.** ChromIQ's engine cannot jump to such a patch, and the guide asked for it again and again ("Patch not found" over and over). The guide now visits only patches of this chart, and moves on if the engine cannot reach one.
- **Windows and Linux: the Licences page could not show the third-party notices.** Only the macOS build carried LICENSE, THIRD-PARTY-NOTICES.md and the ArgyllCMS licences; the Windows and Linux builds now ship them too.

## v4.3.5-beta.7

### Changed

- **"Measuring with ArgyllCMS instead" says what stops working** (#182). When ChromIQ's own measuring engine cannot use the instrument and ArgyllCMS's chartread takes over, the window now lists, checked against the code, what ChromIQ cannot do until that measurement ends: the sounds for each reading, the reading speed check, the colours, outlines and hover values in the preview, "Was a strip read twice?", confirming a patch read again, the question where to go after a re-read, saving after every strip, the windows for a wrong strip or a very unexpected reading, and Calibrate (K) or clicking the preview to go to a strip or patch. The sentence about doubled beeps is gone. The text is shown and waits for approval (§M).
- **Knut's approvals of 2026-10-15 are recorded**: the beta 5 texts and the eleven file conversion texts. The bullets of "All strips are read, but some patches are not" use a colon instead of a dash.

### Fixed

- **Measuring with ArgyllCMS's chartread counted strips as patches.** A chart read whole ended on "All strips are read, but … patches still have no reading" instead of "All Strips Read", the next window said "You have read 25 patches" when 25 was the number of strips, and the progress stayed at 0 %. Each strip's patches are now counted when chartread reports the strip read (or kept after "very unexpected response"), and patch by patch each patch it reads; fill-up squares are left out. This also applies when chartread is chosen in Preferences.
- **With chartread, a resumed measurement never announced that it was complete, and patch by patch never showed "All Patches Read"** (also the verification window). Both now appear once, at the end; re-reading one strip of a finished chart stays silent as before.
- **A resumed chartread measurement with fill-up squares in its file could count as complete while patches were missing**: completeness is now judged by which patches have a reading.
- **Build Profile, Light theme: "No file selected" was hard to read.** The note now has a grey per theme (contrast 5.1:1 in Light).
- **A converted calibration measurement that could not be saved was reported as a file that could not be read.** It now has its own window saying the folder may be read-only or the disk full, and that your file is unchanged (new text, waits for approval).
- **The detail "txt2ti3: exit code 3" was English in every language**; it is translated now.

## v4.3.5-beta.6

### Fixed

- **Windows: importing an i1Profiler .txt on the Measure tab's Import tab said "ChromIQ needs the ArgyllCMS tool "txt2ti3" to convert this file, but couldn't find it"** (#209), while Tools > Convert i1Profiler converted the same file. The import looked for "txt2ti3" without the ".exe" every Windows program has. It now finds txt2ti3, and spec2cie, which adds the XYZ columns to a measurement that carries only spectral readings. The same was true wherever ChromIQ looked for an ArgyllCMS program itself instead of running it through the log: the scanner reference conversion, the Measurement Report's i1Profiler files, the Build Profile tab's XYZ repair after a .txt import, the N-channel profile check, the gamut mapping of ChromIQ's profile engine, the targen seed of the patch-set editor, the patch count search of Create Chart and the round trip of the layout engine. Every one now asks for the program by its Windows name.
- **The reason a file could not be converted was in English in every language** (#209): the window said "The file could not be converted" in the chosen language and gave the reason in English. Every reason ChromIQ gives when it cannot convert an i1Profiler file or a scanner target reference is now in all 13 languages, says what to do in plain words, and that your file has not been changed. The same for Build Profile's window "This file could not be read as measurement data", which was English in every language. The texts are new and wait for approval (§M, M-CONVERT-*).
- **Build Profile with Run type = Calibration loads an i1Profiler measurement** (.txt, .mxf or .cxf) as well as a .ti3, so a calibration chart measured in i1Profiler no longer has to go through Tools > Convert first. It is converted beside the file you chose (never over an existing file), with the ArgyllCMS programs found by their Windows names too.

## v4.3.5-beta.5

### Changed

- **New and changed texts are shown in the beta right away** (#182, Knut, 2026-10-14): a text still waiting for approval is no longer held back; it is listed as proposed and approved afterwards, without a new beta. Texts that were waiting are now shown, among them a window when the profile engine falls back to another method, and a window when every strip is read but some patches are not ("All strips are read, but some patches are not").
- **Approved by Knut and shown** (#182, 2026-10-14): the Calibration Complete window of a new read lists the same numbered steps as after "Refine / resume", and a verification's "All Strips Read" Summary names suspected misreads with "Read it again before you finish." Patch-by-patch reading has its own versions of both, with a verification's "All Patches Read" window.
- **Patch cards** (#182, Knut): an empty line follows "Difference between the two colours" and its two numbers, and where a sentence meant the patch being judged it now names it, for example "The 4 patches most similar to patch B3 are about ...", in all 13 languages.
- **The help cards' PostScript note says that the choice belongs to the project** and is asked after you click Print in the print dialog, the first time a chart of the project goes to a PostScript printer.
- **Create Chart: the module scrolls on a short window** (1280 x 800) instead of squeezing the "Output" fields over one another; a tall window looks as before.

### Fixed

- **"Restore chart used" followed by the chart's redraw lost two of the chart's files** (#182, Knut): the colorimetric reference of a From Profile Gamut chart and the print record were moved to the old/ folder. Start Measurement then warned that the stored chart differs, the patch cards used the limits for profiling charts with estimated colours instead of the verification limits, and the Measurement Report showed no figures and no cube corners. Every file that belongs to a chart is now listed in one place and kept by the restore and the redraw.
- **A patch the neighbour check had made red did not turn green after a re-read that cleared it** when the two readings were close (#182, Knut, patch B14 at 5.04 then 4.78). It now turns green, as for the patch error limit.
- **"Discard and stop" kept the readings of the session** when the engine had already written them (after "All Strips Read" and a re-read) or when the session ended through "Give Up" in a failure window. The earlier measurement and its confirmed patches are now put back, and the session's file is moved to an old/ folder, never deleted. The window then says the readings are already written and what Discard does.
- **Russian, Ukrainian and Polish: counts of patches read correctly for any number** in the new and changed texts; Ukrainian uses one word for the macOS print dialog's Print button.

## v4.3.5-beta.4

### Changed

- **Texts approved by Knut are now shown** (#182, Knut, 2026-10-13, all 13 translations): the key above the 3D tool's colour view (grey skin, lines, dots) and the "Show:" help that calls the lines seams on the skin; the red warning when strip letters run into each other at a typed label size; on the macOS print dialog route, why the dialog shows a colour profile under Colour Matching and why it does not matter; and, for a PostScript printer, the question with each choice explained, its two choices "Send the colours unchanged (like Photoshop)" and "Let the printer adjust the colours (like Preview)" on the Print Chart tab under "Colours to the printer", the row's help (the project rule, then each choice explained) and the line under it. The question before such a run prints by ChromIQ's own route is now headed "This run lets the printer adjust the colours". The help cards' PostScript note names the choices as the tab shows them.
- **Switching "Use default macOS printer dialog" in Preferences makes each project ask again how a PostScript printer gets the chart** (#182, Knut): at the next print to a PostScript printer through the macOS print dialog, "Send the colours unchanged" or "Let the printer adjust the colours" is asked again and the answer kept for the project. A choice a run was given on the Print Chart tab is kept.
- **Measurement Report: choosing "Validation print check (ISO 12647-8)" selects the ISO 12647-8 limit set in "Judged against", and "Contract proof check (ISO 12647-7)" the ISO 12647-7 set** (#182, Knut). The other standard's set no longer stays; a Custom set of the same standard does. You can change it afterwards among the four ISO sets. The same in Preferences and in "Which presets can be used for verification?".

### Fixed

- **Create Chart: "Measured from Preview" and "Chart layout information" were squeezed on a 1280 x 800 screen when warnings showed**, their rows drawn over one another. They now keep their height and scroll under the preview when the window is short; a tall window shows them as before.
- **Show patch distribution (3D) opens inside the screen's work area** (it was 760 px tall, more than a 1280 x 800 screen leaves).
- **"80 to 100 g/m²" in the CR30 and ColorMunki measuring windows no longer breaks across two lines**, in any language.
- **Russian and Ukrainian: three sentences put the run name after "в" where it needed another case** ("Ничто в запуск 3 ..."); they are rephrased so the name reads correctly. Ukrainian: the From Profile Gamut no-profile text names the module buttons and "Тип запуску" as the tab shows them, and help texts that named GUIDED and MANUAL in English now use the Ukrainian button names.
- **The downloaded disk image (DMG) could be refused by macOS before it opened, with only "Move to Trash" offered** (forum report, M4 Mac Studio). The disk images were signed ad hoc, a signature macOS checks when a downloaded disk image is opened and cannot accept. They are no longer signed; the app inside keeps its signature. Homebrew installs were not affected.
- **A new measurement of a measured verification, stopped part way, looked finished** (Measure tab, #182, Knut). After a read started without "Refine / resume" and stopped at strip E with Save and stop, the preview showed the earlier measurement of that date as read on every strip, and the window "Verification Measurement Saved" came as if the sheet were done. The earlier measurement was kept in the date's old/ folder as promised; it was only painted over the new readings, because the preview was painted before the new readings reached their dated folder. The preview now shows only the new measurement, and a verification stopped with patches unread is handled like a profiling run's: the log says the partial readings are saved, "Refine / resume" is ticked so Start Measurement carries on, and the completion window waits until the sheet is read.
- **After "All Strips Read" and Re-read Individual Strips, the arrow stayed on the strip just read** (Measure tab, #182, Knut). Every read now moves the reader to the next strip, as it does on a finished measurement you open to re-read, for every chart type (calibration, profiling, verification); the last strip stays. Guided refinement with the refinement strips file keeps its own order.
- **The verification chart's "All Strips Read" window has the same Summary as a profiling chart's** (Measure tab, #182, Knut): the reading times and the suspected misreads, as a list under "Summary:", so you can decide whether to re-read or finish.
- **The patch card of a verification sheet whose profile was made after it was printed says why it names the limit of profiling charts with estimated colours** (Measure tab, #182, Knut). The sheet is then compared with the chart's own estimate, as the specification says, and judged with that chart type's limits; the neighbour check's red card now carries Knut's sentence "The profile was made after this sheet was printed, so its prediction is not used.", as the patch error limit's card already did. Whether such a sheet should be judged with the verification limits instead is a question to Knut. Every other chart type was proved to use its own limits: every limit of Preferences ▸ Measurement set to its own value, with readings 0.01 under, exactly on and 0.01 over each limit, on all six chart types (calibration, profiling with estimated colours, profiling made with a pre-conditioning profile, verification through the profile, From Profile Gamut, and the one above), 129 cases on screen and in the test suite. The demo data is made by `scripts/make_limit_edge_demo.py`.
- **Ukrainian: in the Guided Refinement Ready window, "Or follow the output field below" had an empty bold word and said "go to the output field"** (found by the translation review).
- **The Calibration Complete window of a read with "Refine / resume" ends on the same line as the window of a new read**: "These instructions are always visible in the output log below." (#182, Knut). Both windows already had the instrument's steps and the full list of keys.

### Waiting for approval (not shown yet)

- The window of a new read lists the same three numbered steps as the "Manual Re-measurement" one: which strip to read, how to read it (the instrument's own steps), and how to finish (M-CAL-DONE-STEPS, #182, Knut).
- On a verification's closing Summary, the neighbour check's red line ends "Read it again before you finish." instead of "... before you build the profile." (M-MEASURED-SUSPECTS-VERIFY). Until it is approved that one line is left out of a verification's Summary.

## v4.3.5-beta.3

### Changed

- **The patch cards' patch-error and neighbour-check lines are in plain words** (Measure tab, #182, Knut; approved by Knut and Basti). Each line first says what it means, then the numbers: "The 4 patches most similar to it are about ΔE*ab 1.63 off their expected colours. At ΔE*ab 8.07, this one stands out by ΔE*ab 6.44.", "You read this patch again, and the new reading agrees with an earlier one. So it is probably not a misread." Every number carries its unit (ΔE*ab or ΔE00), and the card says once, at the bottom, what the two are (ΔE00 = CIEDE2000, ΔE*ab = CIE76, both on L*a*b* D50). The difference between the expected and the measured colour has a section of its own after the two colours, in both formulas (ΔE*ab and the Measurement Report's ΔE00) and with what the expected colour is based on: the run profile's prediction, the prediction of the profile the chart was made with, or the chart's RGB values read as sRGB. All 13 translations.
- **Six help cards explain how to print the chart, and why, in folded notes** (Help, #182, Knut; approved by Knut and Basti): "Build my first ICC profile", "Build a high-quality profile (2-pass)", "Improve an existing ICC profile", "Print an existing test chart", "Check a finished profile (verification run)" and "Profile my printer with a flatbed scanner". In plain words (what to do first, then why), with a note for PostScript printers in the words of the "Print like" row and one for printers whose driver works in CMYK. The notes are reached with Tab, open with Space, and VoiceOver says whether each is open. All 13 translations.
- **Show patch distribution (3D), "Colours through the profile": the grey skin and its lines now line up** (#182, Knut). The skin is drawn as finely as the lines on it (it was half as fine, so on Knut's HP Color LaserJet 5550 profile its border cut across a line by up to 4 ΔE\*ab near a corner) and is lightly shaded, so its own outline and bulges can be seen. The darker lines are the colours where two of the three ink amounts are at 0 or 100 (for example pure red to pure yellow): seams on the skin, not its outline. On his printer the most colourful colours of most hues come from other mixes (its most colourful green is at G=53), so the skin bulges up to 39 ΔE\*ab beyond the lines. The patches of a From Profile Gamut chart stand about half a spacing inside the skin, as evenly spaced patches do; the chart in Knut's screenshots was made by 4.3.4 (closest pair 0.41 ΔE\*ab) and has holes twice the size of a 4.3.5 chart's.
- **Knut's stepwise grid for From Profile Gamut charts is built, as an experiment that is switched off** (#182, Knut). Measured on his profile at 100, 324, 600 and 1296 patches against the shipped even spread, it is a little more even inside at 1296 patches but reaches the edges, corners and outer skin of the gamut less well at every size, so the shipped selection is unchanged. It is behind a hidden setting until Knut and Sebastian decide.

### Fixed

- **ChromIQ could hang for good, and had to be force quit, after you chose Verification as the run type or switched runs in a verification** (#182, Knut, 4.3.5 beta 2 on macOS 14). Beta 2 asks the profile about From Profile Gamut in the background as soon as a verification run with a profile is chosen. When the window started one of ArgyllCMS's tools while that background work was in the middle of a calculation, the start waited for ever on numpy's maths library (OpenBLAS), which keeps a pool of helper threads that cannot be paused safely at that moment. ChromIQ now runs that library on one thread, set before it loads, which removes the wait everywhere in the app, not only here; the profile build and From Profile Gamut take as long as before (measured: 64.6 s and 2.4 s both ways). Reproduced first: a background calculation and a loop of tool starts hung 10 runs in 10 before the change and 0 in 30 after; driving the window as Knut did (Profiling, Verification, switching runs, over and over) hung 3 runs in 3 within 90 turns before, and not once in 300 turns after.
- **A preset picked in From Profile Gamut did nothing when the run has no finished profile** (Create Chart, #182, Knut). The window "This run needs a finished profile first" now opens and says why and what to do.
- **"By columns / rows" on an X-Rite DTP51 printed two patches fewer per strip than asked, and said the grid did not fit** (Create Chart). The instrument's own max and min patches at the ends of each strip took two of the rows. The warning now comes only when a patch would have to be smaller than 1 mm (about 8 pixels at 200 dpi, 12 at 300) or the instrument's own limit of patches per strip is passed.
- **Ukrainian: the "Strip & row labels" frame was titled "Deletion & row labels".**
- **Russian and Ukrainian: "This run needs a finished profile first" put the run name in the wrong case** ("У Запуск 3 ещё нет профиля"). The sentence now starts with the run name, so it reads correctly for "Запуск 3" and for "Этот запуск" alike ("Запуск 3 ещё не имеет профиля"). Russian "This run has no profile to verify yet" no longer says "профиля" twice.

### Waiting for approval (not shown yet)

- A red warning when strip letters run into each other at the label size you typed, with the size that fits (M-CHART-STRIP-LABELS-CROWDED). The check itself is built.
- The PostScript question and the "Print like" row, explained choice by choice: "Send the colours unchanged (like Photoshop)" and "Let the printer adjust the colours (like Preview)" (M-PRINT-PS-ASK-EXPLAINED, M-PRINT-PS-FORM-CHOICE-EXPLAINED, M-PRINT-PS-FORM-HELP-EXPLAINED).
- On the macOS print dialog route, why the dialog shows a colour profile under Colour Matching and why it does not matter: measured, the printer receives the same job whatever is chosen there (M-PRINT-DIALOG-COLOUR-MATCHING).
- The 3D tool's "Show:" help naming the lines as seams (M-HELP-COLOUR-VIEW-SEAMS).
- A key to the 3D tool's "Colours through the profile" view, above the plot: what the grey skin, the lines and the dots are, each beside a sample drawn as the plot draws it, in the light and the dark theme (M-HELP-COLOUR-VIEW-LEGEND, #182, Knut). Not in the ink-amount cube.

## v4.3.5-beta.2

### Changed

- **The i1Pro built-in presets follow Knut's review of all of them** (#182, Knut). On every i1Pro / i1Pro 2 / i1Pro 3 preset in his table the top margin is 39 mm instead of 38, and on A4 and A3 the bottom margin is 18 mm instead of 19 (US Letter keeps 15). The ruler marks are 7 per patch instead of 5 (2 on the three A3 9.0 mm charts; the two 15.0 mm "Full Page" charts keep 2), and on US Letter they start 2 mm from the paper edge instead of 4. The "Maximised - No Clip-border" charts, the photo cards and the Red River charts are unchanged.
- **Six i1Pro presets carry the name of their patch set**: the A4 and US Letter 156p (8.0 mm) charts and the US Letter 162p (7.5 mm) chart end in "-Uniform 5x5x5-Quarter Page", the A4 and US Letter 312p (8.0 mm) charts and the US Letter 324p (7.5 mm) chart in "-Uniform 6x6x6-Half Page". Your choice of which presets the lists show is kept.
- **"i1Pro · A4-484p-1page-Portrait-w7.5mm-Uniform 7x7x7" and "i1Pro · A4-1200p-3pages-Portrait-w8.5mm-Uniform 9x9x9-Edge Emphasis" are laid out like the other i1Pro presets** (#182, Knut): Knut's own layouts, with i1Pro margins, ruler marks and a columns-by-rows grid, replace the 10 mm margins they had. Their patches are unchanged.
- **New preset: "i1Pro · Letter-324p-1page-Portrait-w15.0mm-Uniform 6x6x6-Full Page"**, the US Letter sibling of the A4 "Full Page" chart (#182, Knut).
- **The i1Pro 3 Plus presets mark the ruler with 2 marks per patch, 2 mm long, at the top and bottom only** (before: 3 per patch, 1 mm, also down the sides) (#182, Knut).
- **On a PostScript printer, how the macOS print dialog sends the chart is chosen for the project, and asked after the dialog** (Basti). When you close the macOS print dialog with Print on a PostScript printer and nothing is chosen yet, a short window asks how it should get the chart: "Print like Photoshop (Photoshop Manages Colors)", the default and 4.3.5 beta 1's way, where the chart's values go to the printer unchanged, as its own RGB, as Photoshop sends a photo with "Photoshop Manages Colors" and the printer profile; or "Print like Preview and most other apps", which sends it as 4.3.4 did, marked as sRGB (or with the profile set in ColorSync Utility), and the printer adjusts the colours with its own settings, as for prints from Preview (measured byte for byte the same job as 4.3.4). Cancel prints nothing. The answer is kept for the whole project, because the calibration is the first step and the profiling runs follow it: the calibration chart, every run and their verification charts print that way and are not asked again. A run can have its own choice with the new row **Print like** on the Print Chart tab, shown once a choice applies to it; a run refined from another keeps that run's choice. The tab no longer words anything from the printer the dialog opens on, since you choose the printer in the dialog. The texts are in Basti's words. Canon, Epson and other raster printers are unchanged, measured byte for byte against 4.3.4 on both routes.
- **The Calibration Complete windows of a CR30 and a ColorMunki / i1Studio say what must lie under the chart** (Measure tab, #182, Knut). These instruments have no reading board, so on thin paper (80 to 100 g/m² plain paper) the colour of the table shows through into every reading. One paragraph under the instrument's steps, "Lay the chart on a white surface", says to lay the chart on a white, even surface, such as a stack of white paper or of the same paper, as the "Build my first ICC profile" card does. Not for the i1Pro, whose board is white.
- **The first click on From Profile Gamut no longer freezes the window** (Create Chart, #182, Knut). Working out how many reference colours your profile can print took about 5 seconds the first time (measured on Knut's HP Color LaserJet 5550 profile), and the window waited for it. ChromIQ now asks in the background as soon as you choose a verification run with a profile, and the count line says "Asking your profile..." until the answer is in, usually before you click.
- **Show patch distribution (3D) can show the chart as colours** (#182, Knut). A new **Show:** choice switches between **Ink amounts (RGB cube)**, as before, and **Colours through the profile (L\*a\*b\*)**: each patch where the run's profile says it lands as a colour, drawn to scale, inside the outline of everything the profile can print (its edges and sides). A From Profile Gamut chart is spaced evenly as colours, which this view shows; in the ink-amount cube the same chart can look crowded in one place and sparse in another, because a printer does not respond evenly to ink amounts. On Knut's laser printer, 56 % of the ink-amount cube makes only 5 % of its colours.
- **A run that prints "like Preview" is asked before ChromIQ's direct route prints it on a PostScript printer** (Print Chart tab, Basti). The direct route can only send the chart the way Photoshop does, so a window offers "Use the print dialog" (the default: the same pages through the macOS print dialog, the printer already chosen), "Print anyway", or Cancel.
- **The help of the "Print like" row is headed "Choose the way you print your photos"** (Print Chart tab, Basti).
- **A tall patch card gets wider instead of taller** (Measure tab, #182, Knut). A hover card is at most about two thirds of the screen's height; a longer card first gets longer lines, then two columns side by side, and may reach over the panel beside the chart, so it fits on a 1280x800 or 1440x900 screen without running off the window. Short cards are unchanged.

### Fixed

- **"By columns / rows" could print one patch fewer per strip than asked** (Create Chart, "Prioritise chart area", #182, Knut). With 20 columns and 20 rows on A4 and margins of 40 / 14 / 26 / 26 mm the chart had 19 patches per strip, and 25.5 mm at the bottom gave 20 again. A rounding step in the patch height came out a hair too large exactly when the margins divided evenly into the rows. The patch height now always adapts so the strips and patches per strip you set are kept. A grid that cannot fit at all (more strips or patches than the paper with its margins can hold) is no longer printed short without a word: Create Chart says so in red and names what to change.
- **A chart sent to a PostScript printer through the macOS print dialog had no title or program name in the print queue.** It now carries the chart's file name and "ChromIQ".
- **A paper a PostScript printer does not list went through the macOS print dialog as a job that named another paper** (an A3 chart on a printer without A3: the job said Letter, the chart asked for A3). ChromIQ now checks the paper against the printer's driver file and, if the printer does not offer it, prints nothing and says so ("This printer does not offer this paper size").
- **"Nothing between here and the paper changes the colours" was said where the colours are converted on the way**: a verification sheet through the profile on a printer whose driver takes CMYK, or a PostScript printer set to "Preview and most other apps". That sentence is left out there.
- **The macOS print dialog route no longer describes a printer you may not print to** (Print Chart tab, Basti). The tab used to word its notice, the verification note and the PostScript row from the printer the dialog would open on, while you pick the printer only in the dialog. The notice is now the same for every printer and leaves out the paper-profile sentences, which are untrue on a PostScript or CMYK printer; what depends on the printer comes after the dialog. A printer whose driver works in CMYK gets the CMYK hint in a window after the job, once per run. Printing itself is unchanged.

- **A long button in a message box could be squeezed until its label touched its edges** (macOS). The button row of a message box does not get the width of the box's icon, but that width was counted as room for the buttons; measured on the PostScript question, whose middle button had no padding left. The box is now wide enough for its buttons.

### Waiting for approval (not shown yet)

- **The help of the "Print like" row and the line under it would say that the choice is the project's** (Print Chart tab): that the way chosen at the project's first print to a PostScript printer is kept for its calibration, its runs and their verification charts, and that a choice made on the row is this run's own and leaves the project's as it is. Until approved the approved texts stay.

## v4.3.5-beta.1

### Changed

- **"I read strip B" now counts the reading as strip B.** When "Was a strip read twice?" asks about a reading filed under the strip that was due (say C) and you answer **I read strip B**, the reading is counted and judged as strip B: the patch error limit, the strip test, the neighbour check, the outlines, the hover cards and the saved measurement all have it as B, in place of B's earlier reading. The reader's arrow stays on C, which still has to be measured. **Keep, it is strip C** counts it as C and moves on to the next unread strip, and **Re-read strip C** works as before. ChromIQ's measuring engine moves the reading itself, spectral values included, so the measurement file holds it under B. The window's line for that answer says so (#182, Knut).
- **Thresholds are compared at two decimals, not one.** Every threshold in Preferences ▸ Measurement is now compared, and shown on the patch cards, with two decimals: at a limit of 5.00, ΔE 5.00 is not red and 5.01 is. The table shows every threshold with two decimals; the arrows change it by 0.50 a click, and you can type any value such as 4.35. Values you set before are kept exactly (#182, Knut).
- **Install Profile names the installed copy after a description changed after the build, inside the profile too.** With "Name the installed copy after the description" ticked, the installed copy's file name and the description stored inside it both follow the description as it reads when you click Install. Your project's own profile file keeps its name. (#182, Knut)
- **Install asks before it replaces an installed profile of the same name, and lets you give the installed copy another name** (#182, Knut). The window holds the name in a field you can edit: keep it and Replace overwrites the installed profile, change it and Install installs beside it under the new name (if that name is installed too, the window says so). Cancel installs nothing. Only the installed copy is renamed; the profile in your project keeps its name, and with "Name the installed copy after the description" ticked the new name is written inside the installed copy too. On every Install button: Build Profile, Apply Calibration, Check & Refine and the scanner window.
- **A verification chart from a preset or Manual now prints through the run's profile by default** (#182, Knut), also when the run's earlier verifications were printed raw. You can still choose Raw.
- **A From Profile Gamut chart is spread evenly over everything your printer can print** (#182, Knut). Its colours now fill the profile's whole range evenly, the spacing follows the number of colours you choose, no two sit closer together than they need to, and evenly spaced grey steps run from black to white. On Basti's Epson ET-8550 324-patch chart the largest empty place in the printer's range went from 35.7 to 13.0 ΔE, and the closest two colours from 2.9 to 11.2 ΔE apart (grey steps aside). Each chart size is spread on its own, so a smaller chart is no longer part of a larger one. Charts you already made stay as they are.
- **The colours a From Profile Gamut chart is chosen from now reach beyond sRGB and Adobe RGB** (#182, Knut). ChromIQ's list of 5,960 colours, chosen in sRGB, is joined by a whole 22 × 22 × 22 cube in ProPhoto RGB (10,648 colours), so wide-gamut printers are tested in their strongest colours too. Building a chart takes about a second longer on a large profile.

### Fixed

- **A red patch flagged by both the patch error limit and the neighbour check showed no colour range on its card** (Measure tab, #182, Knut). Its card now names its range and what that range has confirmed so far, above the lines saying why only its own re-read can turn it yellow.
- **The colour range that took purple is called "blue/purple"** on the patch cards, as the other merged ranges carry both names (#182, Knut).
- **"Strip read twice: none found" after strips were read again on purpose** (the window that closes a measurement, #182, Knut). That line is about a reading that looked like another strip; it now says so ("Was a strip read twice? No reading looked like another strip."), and a new line names the strips you read again. The summary is a bullet list under "Summary:".
- **Check & Refine said "4 of 1296 patches (0%)"**: the share now has one decimal (0.3%), there and in the From Profile Gamut count line (#182, Knut).
- **"Show patch values on hover" is on by default** for a new installation (your saved choice is kept), and the neighbour check's help and the Measure tab's help say what you will see as the outlines settle, what to do about it, and how to use the limits to find patches (#182, Knut).
- **A PostScript printer received the chart colour-managed through the macOS print dialog** (#182, Knut). The dialog route handed it the chart marked as sRGB (or, with a profile set in ColorSync Utility, as a colour table from that profile), which the printer converted with its own colour rendering, and the dialog offers no way to switch that off. ChromIQ now sends a PostScript printer its own PostScript with the dialog's settings, the chart as the printer's own RGB, exactly as the direct route does. Measured on a generic PostScript queue and an HP Color LaserJet 5550 queue: every chart pixel unchanged, every dialog option in the job. Canon, Epson and other raster printers get byte-for-byte the same job as in 4.3.4. A profile made from a chart printed through the dialog to a PostScript printer with 4.3.4 or earlier includes the printer's own conversion: print its profiling chart again.
- **The Print Chart tab now says how to use the macOS print dialog for a verification chart** (#182, Knut): choose paper, media type and quality as for your photos and the profiling chart, and leave the colour settings alone; a sheet printed through the run's profile needs no profile installed or chosen in the dialog, because ChromIQ converts it itself and keeps macOS and the printer from converting it again. After a job to a PostScript printer the status line says the chart went as the printer's own RGB. On a printer whose driver takes CMYK the note leaves this out, because macOS converts the chart there itself, as the notice above it says.
- **A chart that is not RGB, sent to a printer whose driver takes RGB, is no longer printed without a word** (Print Chart tab, standard route). macOS would turn its ink values into RGB colours on the way, so ChromIQ says so first and offers Print Anyway or Cancel, and the status line afterwards says the colours were converted.
- **On a printer whose driver takes CMYK, the chart printed through the macOS print dialog came out differently depending on the profile set for the printer in ColorSync Utility** (macOS print dialog). ChromIQ gave the chart that profile, as it does on a Canon, an Epson or a PostScript printer, where it keeps the chart's numbers unchanged; but when the driver takes CMYK raster (for example the CUPS sample HP DeskJet driver, or Gutenprint with its Color Model set to CMYK) macOS converts the chart into CMYK from the profile it carries and ignores an RGB profile set in ColorSync Utility, so the profile only changed the result. ChromIQ now sends the chart as it is on such a job, and no longer warns that the chart may not print with its own colours there. It decides this from the driver file and the colour model the job carries after you close the dialog, and checks it again on the job the printing system holds; anything it cannot tell for certain is treated as before. Canon, Epson, PostScript and RGB raster printers, and Gutenprint in its standard RGB colour model, are unchanged.
- **A CMY + orange chart printed its orange as black** (Print Chart tab, standard route). Every printing path chose the colour space from the number of channels in the chart, so a chart of four inks that are not CMYK went as CMYK. The colour space now follows the chart's inks (its `.channels.json`, else its `.ti2`): CMYK as CMYK, CMY as CMYK with no black (PostScript has no CMY space, and that is what ArgyllCMS printtarg writes), any other ink set (CMY + orange, CMYK + orange + green, light inks) as DeviceN with every ink named. RGB charts send exactly what they sent before, measured byte for byte on PostScript, RGB raster, CMYK raster, Canon and Epson queues and their PDF and TIFF fallbacks.
- **Charts of five to seven inks could not be printed from the Print Chart tab** ("Cannot read TIFF file"). Their pages are now read and split with every channel, so they print on the standard route; the macOS print dialog route refuses them with its message instead of failing to open them.
- **The ChromIQ layout engine wrote a CMY chart as an RGB picture of its inverted ink values**, which the printing paths then sent as RGB colours. It now writes it as printtarg does, CMYK with no black, and a CMY chart the engine made earlier is printed the same way (its values are converted exactly when it is read). The engine also no longer marks a chart of four other inks (CMY + orange) as CMYK, and its vector PDF follows the same rules.
- **Messages about a chart that is not RGB name its inks** ("CMY, 3 inks", "CMYK + Orange, 5 inks") instead of "CMYK".
- **The i1Profiler export of a CMY or CMY + orange chart wrote a traceback into the log.** i1Profiler patch sets carry RGB, CMYK or CMYK plus extra inks only, so the export is skipped for other ink sets with one line saying so.
- **"Approximate colours, the ink values in the file are exact" covered the column letters on the Print Chart tab.** It sits in the preview's Inks row on every tab (Create Chart, Print Chart, Measure), also for a CMY chart, on one line whenever the row has room; only in a window too narrow for it is it shortened, with the whole text in its tooltip.
- **The note on a printer whose driver takes CMYK** (macOS print dialog route) now says how photos must be printed to match the profile, from Photoshop and from Preview, in Basti's words, and is shown in place of the notice's sentences that do not hold there.
- **The Russian Print Chart tab was wider than its pane for a verification run** (1280-wide window): the "How this chart is printed" box needed 582 points in a 534-point pane, so its right edge and the text under it were cut off. It now fits in all 14 languages at 1280 × 800.
- **A help-card test failed when the computer's default printer had larger margins**, for example after printing through the macOS print dialog to another printer made it the default. The test now measures against a PDF page, so it no longer depends on the default printer.

## v4.3.4

**Fixes from Knut's tests of 4.3.3.** Misread outlines are judged only after "Was a strip read twice?" is answered, and a value exactly on a threshold no longer counts as over it. Install Profile on the Build Profile tab works again, printing a chart again no longer makes it look changed, and From Profile Gamut charts cover the printer's strongest colours. Printing a verification chart through the macOS print dialog is explained on the Print Chart tab and checked more closely, including Epson's own colour matching.

### Fixed

- **A strip turned red behind "Was a strip read twice?", and stayed red after the answer.** With the reader on strip C, reading strip B again filed B's colours as C, and ChromIQ judged them as C at once, before the question was asked, so all of C was outlined red (or yellow) behind the window and kept that after "I read strip B". A reading the question is about is now judged only once it is answered, and for the strip the answer gives it: **Keep** (or closing the window) judges it as the strip it was read on, **Re-read** and **I read strip B** set it aside unjudged, and the strip shows no reading until it is read again. Nothing changes behind the open window (#182, Knut).
- **A patch exactly on a threshold was outlined red.** Patch B3 turned red at ΔE 3.0 with the neighbour limit at 3.0. Every threshold in Preferences ▸ Measurement now compares at one decimal, as the patch cards show the values, and only a value above the threshold is flagged: at 3.0, ΔE 3.0 is not red and 3.1 is. This applies to the patch error limit, the strip test, the neighbour limit, the colour-neighbour radius (a patch 15.0 away is within a radius of 15.0) and the same-reading tolerance (a re-read 3.0 away is the same reading at 3.0) (#182, Knut).
- **Install Profile on the Build Profile tab did nothing.** After a profile was built, making a chart (for example a verification chart) emptied the tab's profile but left the button enabled, so pressing it later installed nothing and said nothing. The button now follows the profile: it is enabled exactly when the selected run has a built profile, the profile comes back when you return to that run, and a profile restored at start-up can be installed straight away. Both Install buttons (Build Profile and the Profile Quality Assessment window in Check & Refine) write the same line in their tab's log, naming the folder the profile was copied to, and both give a refined (merged) profile the project's name in the system folder instead of "merged" (#182, Knut).
- **"Stored chart differs" after printing the same verification chart again.** The print record (`<name>-verify.print.json`, which says when and how the sheet was printed) was compared as if it were part of the chart, so printing again and starting a new measurement on the same date raised the window for a chart nobody had changed. Only the chart files decide now; the window still appears when the chart itself is different. The record of the earlier print is kept with the earlier measurement in the date's `old/` folder, and the new print's record goes with the new measurement (#182, Knut).
- **"Before you measure this verification chart" was bold from top to bottom, and wide.** macOS draws a message window's text in bold, so the whole window was. Only its two headings ("Before you measure this verification chart" and "What the report does with a metric this chart cannot answer") are bold now, the rest is in the normal weight, an indented line of the metric list stays indented when it wraps, and the window is about a fifth narrower (768 instead of 968 points). On a screen too short for it the one-line version keeps that width too, where it opened about 1000 points wide (#182, Knut).
- **A chart macOS converted after all could still be reported as printed with application colour matching only** (macOS print dialog). When the chart could not be given the profile the job prints with, ChromIQ warned only for printers whose driver file lists profiles, not for a printer with a profile assigned in ColorSync Utility, such as a PostScript printer set up with your own profile. The warning "The chart may not print with its own colours" now appears for every job that prints with a profile the chart did not get. When the chart does get it, as it normally does, nothing changes: its numbers reach the printer unchanged, measured on a queue set up like Knut's HP Color LaserJet 5550, also with another profile chosen in the dialog's Color Matching panel.
- **A verification chart made From Profile Gamut left gaps at the edge of the printer's range.** Its colours were the first ones from ChromIQ's colour list that the profile can print, which spread them well over the screen's (sRGB) range but not over your printer's: the strongest colours the printer can make were thinly covered, and on Knut's 324-patch chart the largest gap was 16 ΔE from the nearest patch (24 on a 100-patch chart). The colours are now picked to be as far apart as possible within the profile's range, starting from the eight cube corners, white and black, which brings those gaps down to 11 and 15 ΔE. The same profile and patch count still give the same chart, and a smaller chart's colours are still part of a larger one's. Charts you already made are not changed; only a chart generated again picks the new colours. Some of the gaps seen in the patch distribution view are not gaps in colour: the view plots the printer's RGB values, and in the blues, for example, a large step in RGB is a small step in colour (#182, Knut).
- **The Print Chart tab said nothing about printing a verification chart** (macOS). With Run type Verification it now says, under its notice, to print the chart on the same printer, paper, media type and quality as the profiling chart, and by the same route; and why the route matters on a PostScript printer. With the macOS print dialog on, it also says to leave the dialog's colour settings, including its Color Matching panel, as they are (#182, Knut).
- **On a PostScript printer with your own profile set in ColorSync Utility, the status line now says the chart went with that profile** (macOS print dialog), so macOS left its colours unchanged, as it does for a Canon or Epson paper profile. It said only "application colour matching" before. Printers whose driver takes raster data never get this sentence, because there it would not be true (#182, Knut).
- **Choosing Epson's own colour matching in the macOS print dialog's Color Matching panel went unnoticed.** The job then carried the Epson option instead of ColorSync, and the status line still confirmed it. ChromIQ now sets it back to ColorSync after you close the dialog, as a print from Photoshop has it, and checks the job for it: the job is then the same as with the panel left alone. Canon's own colour matching and a PostScript printer's "printer specific" choice in that panel already changed nothing. The status line now says when ChromIQ set it back, and a window says so if the job still carries the Epson option. Measured the same way on more drivers (Epson SC-P600, Canon PIXMA iP8750 and PRO-100, Brother MFC-9460CDN, HP Color LaserJet 5550 and Photosmart Pro B9100, Gutenprint): only Epson's choice reaches the job; the others' choice changes nothing once ChromIQ has set the job to application colour matching.
- **The print confirmation window named the paper twice** ("Media Size: A4" and, three rows lower, "Media size: 210 × 297 mm"). The millimetres now follow the paper's name in its row: "Media Size: A4 (210 × 297 mm)" (#182, Knut).

## v4.3.3

**Misreads caught while you measure, and charts printed the way your photos print.** ChromIQ 4.3.3 outlines a patch that is probably a misread in red, one a re-read showed to be real in yellow and one a re-read corrected in green, with Knut's neighbour check and every threshold per chart type in one table. On a Canon or Epson the chart now reaches the printer in the state a photo printed from Photoshop does, with the paper profile, quality and resolution the printer's own dialog sets, and macOS no longer changes its colours on the way. Verifications are judged against what your profile predicts, the chart preview shows the sheet as it will print, the CR30 and Read single patches work more reliably, and on a Mac ChromIQ and ArgyllCMS install together with Homebrew.

### New

- **Install with Homebrew on a Mac, together with ArgyllCMS, in one command.** `brew install --cask itsab1989/chromiq/chromiq` installs the stable version, `brew install --cask itsab1989/chromiq/chromiq@beta` the newest beta, and `brew upgrade --cask chromiq` keeps it up to date. ChromIQ then opens straight away: the cask removes the macOS download quarantine, so there is no "could not verify" warning and no right-click and Open. You need [Homebrew](https://brew.sh) itself first; the DMG downloads work as before. Each release also lists two Mac files ending in `_homebrew.dmg`: identical copies that Homebrew downloads, so its installs can be counted separately. If you download by hand, take the DMG without `_homebrew` in its name.
- **Red, yellow and green outlines while you measure.** Red: the reading is far from what the chart expects and is probably a misread, so read it again. Yellow: the difference is real, confirmed by a re-read that gives the same colour, by similar patches read in other strips, or learned by its colour range once three patches of that range were confirmed; no need to read it again. Green: a misread that a re-read corrected. A re-read is compared with every earlier reading of the patch, so a third reading that matches any earlier one settles it. The hover card says which outline a patch has and why, with the numbers, and the outlines are kept with the measurement.
- **Knut's neighbour check finds misreads the limit cannot see, on every kind of chart.** A patch is outlined red when its error is more than the neighbour limit above the median error of the 2 to 4 read patches nearest to it in expected colour. It is checked again after each strip (or patch) and when a measurement is opened, and every patch card shows the comparison. On 3,840 patches of real profiling sheets it outlines 2 at the default limit.
- **Every misread threshold in one table, per chart type**, in Preferences ▸ Measurement. The columns are Profiling charts with estimated colours, Profiling charts made with a pre-conditioning profile, Verification charts and Calibration charts; the rows are the Patch error limit (95 / 20 / 5 / 95), the Strip test (on / on / off / on), the Neighbour check with its Neighbour limit (10 / 5 / 3 / 10) and Colour-neighbour radius (15 / 30 / 30 / 30), and the Same-reading tolerance (3). All values are ΔE*ab, and each has a tooltip and its own help.
- **"Was a strip read twice?"** (ChromIQ's measuring engine, strip mode). When a strip reads very like one you already measured, ChromIQ asks, with **Re-read**, **Keep** and **I read strip B**. A reading you do not keep is set aside, and its strip counts as unread until you read it.
- **Continue to next or jump to unread.** After you read a strip or patch again while others are still unread, ChromIQ asks once per measurement where the reader should go next.
- **Press K to calibrate during a measurement** (ChromIQ's measuring engine, strips and patch by patch). The instrument calibrates before the next strip or patch, and the same one is offered again. An optional **Calibrate** button can be switched on in Preferences ▸ Measurement.
- **The closing window of a measurement sums up the suspected misreads**: the patches still red, those a re-read kept as real or corrected, and what "Was a strip read twice?" asked.
- **The computer stays awake while you measure**, also during long pauses between strips. Your normal sleep settings apply again as soon as the measurement ends, however it ends.
- **The chart preview shows the sheet as it will print.** Once a run has a profile, Create Chart, Print Chart and Measure show the chart through it (a verification printed through the profile is converted exactly as the print converts it). The small icon in the preview's top right corner, or ⌘Y (Ctrl+Y), switches to the raw device values, and its **Paper white** button shows the paper in its own tone, like Photoshop's Simulate Paper Color. Nothing printed changes.
- **Verifications are judged against what your profile predicts.** While a verification sheet ChromIQ printed is measured, each patch is compared with the profile's prediction for the ink values that really went to the printer. The Measurement Report compares the colours inside the profile's gamut with the colours the sheet was converted from (for example sRGB), and a new **Profile accuracy** table compares every patch with the profile's prediction; a figure over its limit there fails the sheet. Prints made with the perceptual or saturation intent are judged on the profile's accuracy.
- **Verifications from an earlier profile.** When a run's profile was replaced after its verifications were measured, choosing Verification says so and offers to archive them and make a new chart from the current profile.
- **The Print Chart tab has a quality row** for Canon and Epson printers. It lists the qualities the driver allows for the chosen paper, marks the highest and the dialog's standard, and preselects the quality you last used for that paper in the macOS print dialog. Print your photos at the same quality.
- **ChromIQ checks every print job** (macOS). After each print the status line says what the printing system really holds for the job, and a window says so when that is not what ChromIQ sent.
- **Read single patches: delete and undo.** Select one or more readings and press Backspace or Delete, click **Delete**, or right-click; **Undo delete** (or ⌘Z in the list) puts them back until the next reading. Save writes exactly what the list holds.
- **The CR30 logs which unit and firmware it is** at every connect, over USB and Bluetooth (model, serial, software and hardware version). The last unit's details head the CR30 Bluetooth report (Tools ▸ Instruments).
- **CMYK and multi-ink measurements can be imported** into a run whose chart has the same inks, on the Measure tab, in Build Profile and in Check & Refine; i1Profiler `.mxf` and `.cxf` files of a CMYK chart too.
- **A new i1Pro preset by Knut**, "A4-324p-1page-Portrait-w15.0mm-Uniform 6x6x6-Full Page", the same 324 patches spread over the whole page. ChromIQ now has 189 built-in chart presets.

### Changed

- **A Canon or Epson print job carries what a Photoshop print carries.** With "Photoshop manages colours" that is application colour matching, plus the paper profile, quality and resolution the printer's own dialog sets for the paper, read from the installed driver. On photo and fine-art papers Canon's own colour processing is off; on plain paper, cards and discs it stays on, as it does for a Photoshop print. A Canon on Baryta, fine-art or heavyweight paper is fed from the manual feed. HP and other printers get the same job options as before.
- **Paper profile tables ship for many models, and ChromIQ learns the others.** Canon PIXMA PRO-100, PRO-200S, PRO-300, PRO-310, PRO-10S, iP8750, iX6850 and imagePROGRAF PRO-1000, PRO-1100, PRO-2100, PRO-2600, PRO-4100; Epson ET-8550, ET-18100, XP-8600, XP-8700, XP-970, XP-15000, L800, L805, L810, L850, L1800, SC-P400, SC-P600, SC-P700, SC-P800, SC-P900, SC-P5300, SC-P6000 to P9000, Stylus Photo R1800, R1900, R2000, R2400, R2880, R3000, 1390, 1400, 2200, Stylus Pro 3800 and 3880, PictureMate PM-400 and PM-520; DNP DS620, DS820, QW410, DS-RX1, DS40 and DS80. For a printer or paper ChromIQ does not know, the Print Chart tab says so before printing and offers to print once through the macOS print dialog; ChromIQ then remembers the paper profile the dialog chose.
- **ChromIQ's own printing sends the chart as an exact-size PDF by default**, so it prints at exactly 100 % where macOS used to shrink it into the printable area (91.5 to 98.5 % measured). This applies only while "Use default macOS printer dialog" is off. Your setting is switched on with this update; untick it in Preferences if you want the TIFF back, and that choice is kept.
- **The misread limits have new defaults.** The Patch error limit is now 95 for charts with estimated colours (it was 50), 20 for charts made with a pre-conditioning profile and 5 for verifications. If you had changed the limit in 4.3.2, your value is kept for charts with estimated colours and for calibration charts, and a strip test you had switched off stays off on profiling and calibration charts.
- **Check & Refine always offers refinement** when a patch is above your limit, and advises starting over only when more than half of all patches are. It lists the strips to re-measure first, each with the reason, then the other strips above your limit, worst first; names the ΔE formula on every number; and is no longer influenced by red or yellow outlines. The saved Quality_Check report says what the window says.
- **A strip read up to 2 % faster than your instrument's limit is reported as close to it**, not as too fast: that is about how far the computer's clock can be off.
- **After you read a strip of a chart that is already complete, the reader moves on to the next strip.**
- **Each ink's ramp starts its own strip on a calibration chart**, and a calibration chart is always printed in order: "Randomise patch order" is greyed for it, with the reason.
- **Device Type follows the preset or patch set you pick**, and a patch set that does not fit your printer calibration is refused before anything is built, with a window that says how to get a chart for the calibration's inks.
- **A preset chosen in From Profile Gamut gives the chart its layout, not its colours**: the page is filled from your profile's gamut plus the 8 cube corners.
- **The stamp down the right edge is off on a new target**, every built-in preset switches it off, and Guided charts are printed without it.
- **Restore Used Chart and "Replace the stored chart" keep the chart they replace** in an `old` folder.
- **The Verification box opens on the latest dated verification**, so its measurement shows on the Measure tab at once.
- **"Which presets can be used for verification?" answers at once and counts each preset two ways**, with its own colours and filled From Profile Gamut (162 of 189 built-ins answer all 18 metrics that way).
- **Profile Description is one field in Guided and Manual**, and emptying it in either mode brings back the automatic name.
- **Inspect a measurement and Inspect a profile** save as "Measurement inspection - <name> - <date and time>.txt" (and "Profile inspection - …") into the `reports` folder of the file's run or project, never overwriting an earlier one, and never into a folder you cannot write to.
- **Charts come out the same on every computer**: chart text is now always laid out the same way, whatever text libraries the computer has.
- **Read single patches is easier to read**: the selected reading keeps its colour swatch and uses the window's green, the hex code on a swatch is readable on dark and light colours, a divider lets you make the notes smaller, the window opens tall enough for eight readings, and on a narrow screen Save and Close move to a second row.
- **The learned CR30 white-tile value is filed under the serial the instrument states**, over USB and Bluetooth alike; nothing has to be taught again.
- **Smaller things**: the report's colour swatches are wider; Generate report always asks whether to update or create; "Save report as PDF…" is greyed while no report is shown; seven of Knut's presets use the near-neutral offset he set for them, and two i1Pro presets have new names.

### Fixed

- **Charts printed through the macOS print dialog on macOS 27 came out with changed colours** (22 of 23 test colours on Canon photo paper, 21 of 23 on Epson). macOS converted the chart into the paper profile chosen in the dialog. ChromIQ now attaches exactly that profile, so the conversion changes nothing, as ColorSync Utility's "Print as color target" does. A profile whose chart was printed this way with 4.3.2 should be made again.
- **A Canon on photo paper used its own colour processing on the direct route**, although ChromIQ said colour management was off: the job named no paper profile. A profile made from such a chart describes the printer with that processing on, which photos printed from Photoshop on that paper do not get.
- **Many Canon and Epson models printed with the wrong paper profile, or none, on the direct route** (PRO-1000, PRO-1100, PRO-200S, PRO-100, every Epson SC-P and Stylus Photo). ChromIQ guessed it from the medium's name, right for 31 of 76 measured media; it now reads what the printer's dialog uses (76 of 76). Epson printers are no longer sent a colour mode their driver does not have.
- **DNP dye-sublimation printers printed the chart with changed colours** on the direct route (white arrived as 235,240,235). The chart now goes tagged with the printer's own profile, as their dialog does.
- **The chart came out shrunk or cut off on ChromIQ's own printing route.** Charts were shrunk to fit (by up to 8.5 %), an A3 chart on an Epson came out at 74 %, an A4 chart on a printer with US Letter as its default went onto Letter, and a landscape chart sent as the exact-size PDF came out unturned and cut off. All now print at 100 %, turned onto the paper.
- **A chart larger than the paper was shrunk onto it without a word.** With the paper size at "Printer Default", nothing compared the chart with the paper; the confirmation window now names the mismatch, even when it is switched off.
- **Picking the paper size in the Print Chart tab reset the Media Type and Print Quality** you had chosen.
- **PictureMate PM-400 and PM-520: the paper size row knew only two of eleven papers**, and every job went onto the 9 x 13 cm default page. Every Epson's paper size row now matches papers by name.
- **Canon imagePROGRAF PRO-2100, PRO-4100 and PRO-2600 stopped with "margin settings of the custom paper size are less than the supported minimum values"** on the macOS dialog route, for 5 x 7 in, 4 x 6 in, roll and custom sizes. Such a page now gets the driver's minimum margins, with the chart unmoved.
- **The colour check after a print could never fail**: it compared its settings with themselves. It now reads the job back (see New).
- **An i1Pro 2 was told to slow down to 240 ms per patch** when 120 ms is enough: the i1Pro 2, 3 and 3 Plus were judged by the first i1Pro's limit, and the lamp's warm-up before the beep counted against your speed. The speed hint also no longer says "165 ms … aim for 165 ms".
- **Measuring hung at start on a Mac whose Bluetooth serial port does not answer** (macOS 27). ChromIQ tells ArgyllCMS to skip that port and starts no reader on it.
- **An unplugged instrument flooded the log** with hundreds of thousands of identical lines, pushing the rest of the session out. Repeats are now counted in one line.
- **"No instrument found" said the instrument had not replied for 5 seconds** when nothing was connected at all. It now says to connect one and press Start again.
- **The red outlines disappeared when a measurement ended**: the redrawn preview used another ΔE formula than the live one.
- **The progress showed 100 % while patches were still unread** after re-reads, and a verification's progress bar fell to 0 % when it was finished.
- **The "next strip" arrows went missing after paging back through the chart**, and the lower reading-direction arrow covered the bottom row of patches.
- **Choosing a dated verification with a measurement did not offer "Refine / resume" or "Show overlay"**, and "Measure anyway" overwrote the earlier measurement instead of keeping it in `old/`.
- **"Stored chart differs" appeared for a chart that had not changed** (with "Save scanner files" on).
- **The Measure tab's questions opened on top of another window**; they now wait until it closes.
- **The Calibration complete window at the start of a resumed measurement listed only two keys**; it lists all of them.
- **⌘Q did not quit ChromIQ** on macOS (Ctrl+Q on Windows and Linux now quits too), and a hidden window could keep ChromIQ from closing without a word in the log.
- **A chart with the strip pattern "0-9" on more than ten strips could not be measured** ("Bad location field value '(null)'"). Labels now follow ArgyllCMS's rules exactly, a pattern that cannot label the chart turns red before anything is built, and sheets already printed are read by ChromIQ's engine as printed.
- **Create Chart failed with "ofps: assert" at an ink limit of 300** with grey steps, single-ink steps or grids at 100 %. The chart now builds with every patch you asked for.
- **The same chart from the same seed could come out differently on a Mac** (strip-reading instruments, printtarg).
- **A chart targen could not build quoted only "targen: Error -"**; the window now shows targen's whole message.
- **A chart printed with a printer calibration would not build after ChromIQ's measuring engine read it** ("Field 'CMYK_C' has unexpected type"). The engine wrote the calibration as `nan`; that is fixed, and measurements already written that way are repaired automatically (the original is kept in `old/`).
- **Apply & Embed (-K) with ChromIQ's layout engine applied the calibration twice**, and a verification of a -K run was not printed through its calibration.
- **The calibration help said a -K chart needs no Apply Calibration.** ArgyllCMS says the opposite, and the help, tooltips and windows now say so.
- **Run type Calibration could rebuild a profile run's chart**, moving its measurement and profile aside, and a preset or patch set followed you to another target. A calibration chart now always goes into the project's `cal` folder.
- **A preset showed CMYK beside RGB patches**: picking a preset left Device Type as it was.
- **Replacing a measured printer calibration never listed the runs built on it.**
- **Check & Refine lost a patch** when a line of its output arrived in two pieces, used the Guided limit in Manual mode, cut lines off in its result window, and grew taller than a small screen.
- **Verify against reference left a file beside a run's measurement**, so the run's Measurement Report judged against the typed-in values.
- **A verification measurement wrote no automatic report**, a saved report's "covers n of the total measurements" changed when runs were deleted, and a duplicated run listed its reports under "Reports including multiple runs".
- **A question window closed without a click could print or build** ("Stuck Print Jobs Detected", "Scan doesn't match the chart").
- **An update could switch back settings you had chosen after an earlier update**, such as "Restore last active tab" or report saving. Each one-time step now runs only for settings older than it.
- **Build Profile offered settings colprof refuses**: the "D65M2" illuminant and Dark Region Emphasis above 3.0 stopped the build.
- **CMYK measurements showed "No device RGB columns"** in the Measurement Report and its views; they now say the view supports RGB charts only for now.
- **A CR30 over Bluetooth could not be found again, or ignored Stop and a restart, after it switched itself off or a window closed while it connected.** The link is now watched: when it drops, the session pauses, keeps every reading and offers Reconnect or Stop session, and closing or quitting always lets go of the instrument.
- **A CR30 press made just after Read single patches said Ready could be lost over Bluetooth.** Read single patches also said "Connected to your CR30 over Bluetooth." twice, and the reader named beside "Detect automatically" did not follow an instrument plugged in or pulled out.
- **Preferences did not fit a 13" MacBook Air** (OK and Cancel were below the screen), the main window could not be made narrower than its width, and the "Approximate colours" note jumped over the controls when the window was resized.
- **Button texts were cut off**: the highlighted button of a window lost a letter at each end, and buttons whose text changes ("Undo auto align", "Install Profile Anyway" and others) cut their longer text. A tooltip also kept the size of the long one shown before it.
- **"Which presets can be used for verification?" cut the preset names short**; every name now has a tooltip too.
- **Older Macs**: every part of ChromIQ runs on macOS 13 again, and Intel Macs from before 2010 can run the universal and Intel downloads. A precaution against a macOS 27 bug that closes programs set to German is in place too.
- **Windows and Linux**: renaming a project only by upper and lower case renames its folder too (Windows); the release ships the same data files as macOS (Windows); the measuring helper ends with the measurement, and the File Structure diagram lines up (Linux).
- **Charts recorded their creation date in your language**; they now use English, as ArgyllCMS does, and older charts are still read.
- **The CMYK true-colour preview could leave a temporary folder behind** after a crash.
- **Translations**: texts that send you to a tab name it as the tab bar does, Japanese and Chinese name the pre-conditioning profile one way, Ukrainian says "білизна паперу" for paper white, and the "Possible paper mismatch" warning and four Print Chart status lines are translated at last.

### Documentation

- **The README and the website explain the Homebrew installation**: the stable version or the beta, switching between them, updating, and uninstalling (your projects in `~/ChromIQ` are always kept).
- **The help explains red, yellow and green outlines**, what each limit is for, and each misread test with its values per chart type; "Where are my files?" names the inspection files and where they go; every measuring help says to start sliding at the beep; and the Print Chart help says what a Canon does on plain paper.

## v4.3.3-beta.18

### Fixed

- **Read single patches: the reader named beside "Detect automatically" follows the instrument you plug in or pull out while the window is open.** It could keep naming the reader it found when the window opened (Start always used the right one). Every 2 seconds the window now asks the operating system whether its list of USB devices has changed, inside ChromIQ, which costs well under a millisecond and opens nothing; only when something was plugged in or pulled out does it work out the reader again. It does not look while a session is running or while the window is closed.
- **Button text that changes no longer gets cut off.** "Undo auto align" in the scanner window (it read "NDO AUTO ALIG" when the window was at its narrowest), the scanner window's build button after switching between a printer profile and a scanner or camera profile (eight languages), "Install Profile Anyway" in the scanner window (Russian), "Hide each set's credit" in Preferences (Swedish) and "Continue Measurement" on the Measure tab (Russian). Each of these buttons now keeps room for all of its texts. The scanner window can get slightly wider in Russian and Ukrainian as a result. In Russian and Ukrainian, "Continue Measurement" now reads "Продолжить" and "Продовжити", as "Continue" does elsewhere in the app: the full wording made the Measure tab's buttons run into each other and past the edge of the panel (Russian), or left them no room to spare (Ukrainian).

## v4.3.3-beta.17

### New

- **Read single patches: delete single readings.** Select one or more readings and press Backspace or Delete (while the list has the focus), click the new Delete button, or right-click a reading and choose Delete. "Undo delete" (the same button, or Cmd+Z in the list) puts them back where they were until the next reading. The other readings keep their names, a deleted number is never given out again, Save writes exactly what the list holds, and closing asks again after a delete while readings are left.
- **The CR30 says which unit and which firmware it is, in the log** (Basti, 2026-10-09). At every connect ChromIQ logs the model, serial, internal id, software and hardware version: over USB from the identity question it already asked, over Bluetooth from the instrument's own read-only device-info question, asked once per connection and given up after 5 seconds without ever holding up a measurement. A software version other than the tested V11.3.0.0.20231219 is marked in the log. Nothing is shown on screen. The last connected unit's details head the CR30 Bluetooth report (Tools ▸ Instruments).
- **ChromIQ can be installed with Homebrew on a Mac, together with ArgyllCMS, in one command.** Use `brew install --cask itsab1989/chromiq/chromiq` for the stable version, or `brew install --cask itsab1989/chromiq/chromiq@beta` for the newest beta. ChromIQ then opens straight away: the cask removes the macOS download quarantine, so there is no "could not verify" warning and no right-click and Open. `brew upgrade --cask chromiq` keeps it up to date, and each release updates the casks automatically. You need [Homebrew](https://brew.sh) itself first. The DMG downloads work as before. From this release on, each release also lists two Mac files ending in `_homebrew.dmg`. They are identical copies that Homebrew downloads, so Homebrew installs can be counted separately. If you download by hand, take the normal DMG, the one without `_homebrew` in its name.

### Fixed

- **A CR30 taught over Bluetooth could not be found by the next session** (Basti, beta 16). Closing Read single patches while the calibration was still connecting let go of the instrument, but the teach-in window then opened a new Bluetooth link on the closed connection, and nothing ever closed it; a CR30 that is still connected stops advertising. A closed connection can no longer open the instrument again, a link that arrives after the window closed is let go at once, the calibration ends when its window has let go, closing from the window really disconnects (it failed on a busy event loop before), and quitting ChromIQ lets go of the instrument.
- **Stop did nothing while the CR30 had switched itself off, and switching it on again did nothing until the window was closed** (Basti, beta 16). The Bluetooth link is now watched: when it drops, the session pauses, keeps every reading and asks "Your CR30 is not answering" with Reconnect and Stop session. Reconnect finds the instrument again and says Ready only once it is connected. Stop ends the session at once and lets go of the instrument, whatever the link is doing.
- **One Bluetooth reading arriving later than the others** (Basti, beta 16): his log recorded no timing, so the cause could not be read from it. Every Bluetooth reading now logs how long it took after the instrument signalled the press, and a reading the instrument was not ready with yet says so, so the next slow one names its cause.
- **A CR30 press made right after Read single patches says Ready could be lost over Bluetooth** (Basti, beta 16). The window said Ready a moment before ChromIQ was listening, and every read threw away the presses the instrument had announced so far, so a press within about a second of Ready, or across the window's 30-second refresh, was dropped without a word. Old presses are now cleared once, before Ready appears, and never afterwards. A press made before Ready (while "Calibration Complete" is still open) is still not used, and the window's notes now say so: "One reading was taken before this window was ready for it, so it was not used. Take the reading again." USB was never affected.
- **Read single patches looks as it should after Basti's hand test of beta 17.** The "Undo delete" text fits its button in every language; the selected reading and the right-click menu use the window's green instead of the system blue, and a selected reading keeps its own colour swatch, framed; the hex code on a swatch is white on dark colours and black on light ones; a divider between the list and the notes lets you make the notes smaller, and the notes keep following new lines after it is moved; the window opens taller, so eight readings fit; and where the buttons are wider than the screen (French on a 1280-pixel screen) Save and Close move to a second row.
- **"Connected to your CR30 over Bluetooth." is said once**, not twice, in Read single patches, and it is said again after Reconnect, for the new connection.
- **The learned white-tile value is filed under the serial the instrument states itself** (over USB and Bluetooth alike) instead of the Bluetooth name. On every unit we know of the name is the serial, so nothing has to be taught again; a value kept under the Bluetooth address or under a different name moves to the serial the next time the instrument connects over that link.

### Changed

- **The neighbour check is Knut's four steps, and it runs on every kind of chart** (#182, Knut 6071673457, 6078174421, 6082015002, 6085694445). For each of the 2 to 4 read patches nearest in expected colour (within the colour-neighbour radius, from any strip, its own included), its error is the ΔE*ab between its reading and its expected colour; a patch is outlined red when its own error is more than the neighbour limit above the median of theirs. That is the very number every patch card shows. The old first test ("buffer": the readings further apart than the expected colours) is gone, and there is no hidden threshold. It now judges verification charts (through the profile and From Profile Gamut) and calibration charts too, with outlines, and it is checked again after each strip is read (patch by patch: after each patch) and when a measurement is opened. Only a patch's own re-read turns it yellow; a green patch turns red again when a later reading of it is a misread. On the real profiling sheets measured with an instrument (Knut's HP laser and two of his runs, an Epson P300: 3,840 patches) 2 patches are red at the default limit 10 (beta 16: 6). On a sheet read through a scanner, whose readings lie a median ΔE*ab 58 from the expected colours, 16 of 315 are red (beta 16: none): with errors that large, patches close in colour differ from each other by more than 10. Neighbours from the same strip change neither number much; the new rule does.
- **Every threshold of the misread tests is visible and can be changed, per chart type, in one table in Preferences ▸ Measurement** (Knut's layout, approved in 6084176226). The columns are Profiling charts with estimated colours, Profiling charts made with a pre-conditioning profile, Verification charts and Calibration charts; the rows are the Patch error limit (95 / 20 / 5 / 95), the Strip test (on / on / off / on), the Neighbour check with its switch, its Neighbour limit (10 / 5 / 3 / 10) and its Colour-neighbour radius (15 / 30 / 30 / 30), and the Same-reading tolerance (3, one value for every chart type). All values are ΔE*ab. Each name carries a one-sentence tooltip, and each test has its own help: what it does, its values by chart type, what it needs, when it runs, the patch colours, and tips (a neighbour limit of 7 to 15 on verification charts for a laser printer).
- **Verification charts: patch error limit 5 instead of 10, and the strip test has its own box, off by default** (Knut 6070058549, 6084176226). Its help explains what the strip test does on a verification chart, measured on four laser verification sheets: about half the red patches on a clean laser sheet, at the cost of some small or partial misreads.
- **Your settings come with you** (settings schema 29, run only for settings older than it). A verification limit still at the old default 10 becomes 5; any other value you set is kept. A strip test you had switched off stays off on profiling and calibration charts. A changed neighbour "buffer" becomes the neighbour limit of the same chart type. A changed limit for charts with estimated colours is also given to calibration charts, which used it until now.
- **The patch cards speak Knut's words** (approved in 6078174421 and 6084176226): "This patch is ΔE 6.2 further from (or closer to) its expected colour than the 4 patches nearest in colour (median)." on every card, "has equal distance" at 0.0; a red card says "Red outline: ΔE 13.2 further from its expected colour than the 4 patches nearest in colour (median), passing the neighbour limit (10.0). Probably a misread: read it again."; the patch error limit is named with its value and its chart type ("reached the patch error limit (20.0, profiling charts made with a pre-conditioning profile), and it stands out from its strip (strip test)"). No card says "buffer" or "read in other strips" any more, topics are separated by an empty line, and every card ends with "Checked again after each strip is read: …" (patch by patch "… after each patch is read") and "See Preferences ▸ Measurement for threshold values."
- **"Which presets can be used for verification?" names its counts** (Knut 6078432080, 6085694445). The line under the list reads "Answering every metric asked, own colours: n" beside the From Profile Gamut count; the column headings' tooltip begins with what the columns count, and a help icon explains own colours (printed through the profile for a verification, printed raw for profiling) and From Profile Gamut (verification only).
- **The Print Chart help says what a Canon does on plain paper** (approved by Basti, 2026-10-09): the driver always uses its own colour processing there, whatever program prints, and ChromIQ prints the chart the same way, so the profile fits prints from Photoshop, Preview and other programs as long as Plain Paper and the same print quality are chosen there.

- **Italian, Norwegian, Polish, Russian, Swedish and Ukrainian: the new misread texts call a chart what the rest of ChromIQ calls it** (review of beta 17). The chart-type columns of Preferences ▸ Measurement, their help, the patch cards and the presets window had brought in a second word ("target", "testark", "wzornik", "шкала") beside the one Create Chart and Print Chart use ("grafico", "kart", "wzorzec", "мишень", "diagram", "діаграма"). Ukrainian now says "понад межу" (more than the limit) instead of "понад межею" (above it).
- **VoiceOver names every number box of the misread table** (its parameter and its chart type); it read out a bare value before.

### Documentation

- **The README and the website explain the Homebrew installation**: installing the stable version or the beta, switching between them, updating, uninstalling (your projects in `~/ChromIQ` are always kept), and what to do when ChromIQ is already in your Applications folder.

## v4.3.3-beta.16

**More printers print the chart in the state your photos print in (now measured on 27 Canon, Epson and DNP models), at the resolution and quality their own print dialog uses; the Print Chart tab offers the quality your photos use; ChromIQ's own printing sends the chart at exactly 100 %; and two measuring glitches are fixed (the next-strip arrows after paging back, and the preview's switch staying open). If a setting changed back by itself after an earlier update, set it again once: it now stays.**

### Fixed

- **Canon PIXMA PRO-10S, iP8750 (iP8700 series) and iX6850 (iX6800 series) were unknown models on the direct route, and the PRO-100's table was a hand measurement** (vendor tests round 2, 2026-10-09). These Canon drivers (16.9x) keep their media database as a binary table that beta 15 could not read, so the direct route stopped with "ChromIQ does not know this printer's paper profiles yet". ChromIQ now reads that table: the paper profile of every paper type at every quality, the qualities each paper type allows, and the quality the Canon dialog picks. It reproduces all 29 paper types measured on the PRO-100's dialog and every paper type measured on the PRO-10S, iP8700 and iX6800 dialogs. On these models the paper profile depends on the quality (Photo Paper Pro Luster is "LU1" at Fine, "LU3" at Normal), and the chart now carries the profile of the quality it prints at.
- **Canon imagePROGRAF PRO-2100, PRO-4100 and PRO-2600** print at the quality their dialog picks for the paper (its own default, for example Photo Paper Pro Luster at the 4th position); the rule ChromIQ used for the PIXMA dialogs (their "Standard" position) gave the next better one.
- **A Canon on Baryta, fine-art or heavyweight paper is fed from the manual feed**, as the Canon dialog does for those papers; the direct route sent nothing and the driver kept the top feed. Read from the driver's media database (102 paper types measured on five models agree), and measured on the PRO-10S, whose binary table does not say.
- **Epson: the direct route sends what the Epson dialog writes for the paper, on every model whose driver is installed.** ChromIQ now works the dialog's values out from the driver's own data the way the dialog does: the colour mode for application colour matching (for example the XP-15000 got "EPSON Vivid" off only on plain paper), the quality, the black ink of the SC-P6000 to P9000 (Matte Black on matte papers) and their paper configuration (thickness, platen gap, suction, roll tension). Checked against every Epson dialog measured in both vendor rounds (25 models). Through the Epson driver's own filter, printed to a capture queue, the black ink and the paper configuration change the commands the printer receives; with them the direct route's stream equals the dialog's.
- **The chart is rasterised at the resolution the printer's own dialog sets for the paper** (Canon and Epson). Both dialogs set the driver's Resolution option per paper type and quality (Epson Premium Glossy 720 dpi where the driver's standard is 360 dpi; Canon PRO-10S 600 or 1200 dpi, imagePROGRAF 300 or 600 dpi), which the direct route never sent. Printed through the Epson driver's own filter to a capture queue, an ET-8550 chart on photo paper then reached the printer in different commands and raster data than the same chart through the dialog; with the dialog's resolution the two are byte for byte the same (also on the SC-P900, SC-P600, SC-P6000, Stylus Pro 3880 and PictureMate PM-400). Canon: 91 of 91 dialog measurements give the same resolution.
- **The Stylus Photo 1390 and 1400 dialogs stay in automatic mode.** The direct route switched them to the custom mode and the driver's standard quality; it now sends the dialog's automatic settings and its quality for the paper. The SC-P900, SC-P700 and SC-P5300 also get the quality their dialog picks (beta 15 sent none).
- **Epson Stylus Photo R2400, R2880, 2200 and SC-P7000/P9000** keep their tables in one folder per ink set, which beta 15 did not look into; they were unknown models.
- **Epson PictureMate PM-400 and PM-520** have no paper profiles and no way to switch the driver's colour off. Their dialog, in application colour matching, sets the custom mode, the paper's quality and the driver's own colour mode (EPSON Vivid on photo papers); the direct route left the driver's automatic mode. It now sends what the dialog sends.

- **DNP dye-sublimation printers (DS620, DS820, QW410, DS-RX1, DS40, DS80) printed the chart with changed colours on the direct route.** They refuse ChromIQ's PostScript, and the fallback sent the chart as a plain image, which macOS converted into the printer's own profile (white 255,255,255 arrived as 235,240,235; measured on all six: none of 21 test colours unchanged). Their driver has no colour setting at all; their print dialog, in application colour matching, tags the job with that same profile, and every colour arrives unchanged. The direct route now does the same: the chart goes tagged with the printer's profile for the media class (for example "DS620(PD)_Natural"), with no other driver setting.
- **A quality chosen in the Print Chart tab on an Epson printed at the resolution of another quality** (beta-16 review). The Epson dialog sets the Resolution from the paper AND the quality (ET-8550 plain paper: Economy 180 dpi, Normal 360 dpi, Fine and Best Quality 720 dpi); the direct route sent the resolution of the dialog's own quality whatever the new quality row said. Over the installed Epson drivers 623 paper and quality pairs disagreed with the dialog; now none does, PictureMate included. Canon was already right (1,210 pairs checked: profile and resolution follow the chosen quality).
- **A damaged Canon media table, or one a driver update lays out differently, is not read** (beta-16 review). A cut-off table was decoded as far as it went, and papers whose profile record was lost got the default profile as if the driver said so; a short one raised an error out of the reader. A table that does not end inside its file, or that names a profile the PPD does not offer, is now left unread and the model is handled as one ChromIQ does not know, honestly. Checked on about 1,700 damaged copies of the four 16.9x tables (cut, overwritten, swapped between models): none crashed, and no cut-off table changed a paper's profile.
- **A chart larger than the paper is no longer shrunk onto it without a word** (beta-16 review, measured on screen on capture queues). With the paper size left at "Printer Default", or on a printer whose paper size the tab does not offer (PictureMate), nothing compared the chart with the paper: an A4 chart went onto a PM-400's 9 x 13 cm paper shrunk to fit, which moves every patch out from under the instrument. The chart is now compared with the driver's default paper too, and when it would be shrunk the confirmation window, which names the mismatch, shows even when it is switched off. The job itself is unchanged.

- **Epson SC-P7000/P9000: ChromIQ no longer guesses which ink-set edition a queue is** (Basti, 2026-10-09). Their driver ships two editions of the model with different paper profile numbers (Premium Luster 260: 4 in one, 104 in the other; 64 of the P9000's 70 papers differ), and the PPD does not say which one a queue is. The direct route used the first edition in silence. Such a paper is now an unknown one: ChromIQ shows the window for a printer whose paper profiles it does not know yet, the user prints once through the macOS print dialog, which asks the printer, and ChromIQ learns the answer, so later prints go straight to the queue (measured on screen on a capture queue). The same holds for the two Stylus Photo 2200 papers listed under both black inks with different profiles (Archival Matte, Watercolor). The shipped table no longer carries the 54 rows of one edition.
- **PictureMate PM-400 and PM-520: the paper size row knew the size of only two of its eleven papers, and the job always went onto the driver's default 9 x 13 cm page.** Epson names its sizes with codes and the PPD keys their dimensions by PageSize names; ChromIQ now matches the two by the name they share, so a 10 x 15 cm chart on "10 x 15 cm (4 x 6 in)" is compared with that paper and the job carries the matching PageSize too (measured: the page in the job went from 94 x 134 mm, the 9 x 13 cm borderless default, to 102 x 152 mm). A row left at "Printer Default" whose paper does not match the chart is set to the paper that does; a size you chose is never changed, and a chart no paper matches keeps the warning. Labels such as "9 x 13 cm (3<2E>5 x 5 in)" now read "3.5". The same matching applies to every Epson's paper size row.
- **The Canon imagePROGRAF "margin settings of the custom paper size are less than the supported minimum values" alert no longer appears on the macOS print dialog route.** A chart page that is not one of the printer's named papers (5 x 7 in, 4 x 6 in, roll widths, custom sizes) became a custom paper with no margins, which the PRO-2100/4100/2600 driver stops with an alert no program can answer. Such a page on a Canon now gets the driver's minimum margins (the PPD's 3 mm), only when no chart content lies inside them; the chart still prints 1:1 at the same place (measured on capture queues: PRO-2100 and PRO-4100 5 x 7 in, PRO-2600 432 x 600 mm, no alert, content unmoved and uncut).
- **Measure tab: paging through the chart during a measurement no longer loses the "next strip" arrows or leaves the preview's indicator open** (Basti, #182 6079656873, beta 15). Back on the page the reader was on, the arrows were missing until a strip was clicked: every page change dropped them. They now belong to their page and come back with it. And when "Next" reached the last page, the keyboard focus it held went on to the indicator in the preview's corner, which opens for the keyboard, so it stayed open on every page; the other page button now takes that focus. Reproduced and checked on screen with a simulated measurement.
- **Epson direct route: an A3 or A3+ chart is no longer printed shrunk onto the driver's default page, and an A4 chart on "A4" keeps its size** (beta-16 review, measured on ET-8550, SC-P900, R3000 and XP-15000 capture queues against beta 15). Beta 15 sent the Epson paper size without the page size that goes with it, so every chart was laid onto the driver's default page: A3 charts came out at 74 %, A3+ at 64 % (60 % on the R3000, whose default is US Letter). The package's page size fixed that, but a chart filling an A4 page then came out at 97 %, because macOS fits a picture into the page's printable area; such a job now goes as the exact-size PDF, which places it 1:1. A chart on "Printer Default" prints exactly as in beta 15 (the same bytes).
- **An A4 chart on a printer whose default paper is US Letter gets "A4"** (beta-16 review, R3000): the size check forgives 8 %, so the chart counted as matching Letter and went onto it at 95 %. The preselection now prefers a paper of the chart's own size over a default it only matches within that tolerance.
- **The paper size the Print Chart tab picks for a chart no longer resets the media type and quality you had chosen** (beta-16 review, measured on screen): picking "A3" for an A3 chart put Media Type and Print Quality back to "Printer Default", so the job lost its paper profile choice.
- **imagePROGRAF on the macOS dialog route: a chart whose only ink near the edge is printtarg's side line now gets the driver's margins too** (beta-16 review). Every ink pixel counted as chart content, and printtarg's info line runs from edge to edge on a 4 x 6 in chart even with -M6, so such a chart kept no margins and the Canon alert came back. Only solid ink (patches, scan markers) counts now; the driver's 3 mm band may clip that line, never a patch.
- **PictureMate: one "Borderless" row instead of two, and the quality note only while a quality is chosen** (beta-16 review). The PPD's own Borderless switch is now set by the row every Epson has; at "Printer Default" the note named a quality that was not there.
- **A settings update no longer resets choices made since the previous one** (beta 16 final). Every new settings schema re-ran all earlier one-time steps, so a value a user had chosen after its step was taken for an old default: the bump for the PDF default would have switched "Restore last active tab" off, ArgyllCMS chart reading back to ChromIQ's engine, report saving back on, the printtarg layout back to ChromIQ's engine, and a chosen 30 for the profile-made-chart limit back to 20. Each step now runs only for settings older than it. The earlier settings updates did the same, beta 15's among them: if one of these settings changed back by itself after an update, set it again in Preferences once; it now stays.
- **A landscape chart sent as the exact-size PDF came out unturned and cut off** (beta 16 final, measured on PRO-300, ET-8550, Gutenprint HP and HP DeskJet capture queues). The PDF's page took the chart's orientation, and macOS never turns a landscape PDF page onto portrait paper: the middle of the chart landed on the sheet and the rest was lost. This hit every Epson job with a paper size since the beta-16 review, and every landscape chart once the PDF became the default. The page now keeps the paper's orientation and the chart is turned onto it, still at 100 % (the TIFF route always turned it).
- **On a Canon with the paper size at "Printer Default", the exact-size PDF printed borderless at 101.7 %** (beta 16 final, PRO-300 capture queue). The job named no paper, and macOS matched the PDF to the driver's borderless A4. The job now names the driver's default paper when it is the chart's size (A4 on the PRO-300), and the chart prints at 100 % with the normal margins.
- **The "Possible paper mismatch" warning and four status lines of the Print Chart tab were always in English.** They are translated into all 13 languages; the warning lost its em dash.

### Changed

- **ChromIQ's own printing sends the chart as the exact-size PDF by default** (Basti, 2026-10-09). This only matters while "Use default macOS printer dialog" is off; the macOS print dialog stays the default way of printing and never uses it. Where macOS refuses PostScript (and on every Canon or Epson), the chart went as a TIFF that macOS shrinks into the printable area: measured on capture queues, 98.5 % on a PRO-300 at "Printer Default", 96.8 % on "A4", 94 % on a PictureMate 4 x 6 in, 91.5 % on an HP DeskJet. The PDF prints at 100 % with the same colours (pixel-identical on the PRO-300, ET-8550 and Gutenprint HP rasters). PostScript printers are unchanged (byte-identical jobs). Users upgrading are moved to ON (settings schema 28): the box was OFF by default since it existed and Preferences writes every setting on OK, so a stored OFF cannot be told from the old default. Anyone who wants the TIFF unticks it again, and that choice is kept. The box's help now says where it applies, that ON is the default, and what OFF really shrinks.
- **The Print Chart tab has a quality row for Canon, and it offers the highest quality** (Basti, 2026-10-09). It lists the qualities the driver's own dialog allows for the chosen paper type, marks the highest and the dialog's standard, and preselects the quality of your last print on that paper through the macOS print dialog, otherwise the standard. A note under the row says to print your photos at the same quality. Epson models get the same row, read from the driver.
- **The quality row's texts (M-PRINT-QUALITY) are approved** (Sebastian, 2026-10-09), and the Print Chart help now says what the row does: on a Canon or Epson it lists the qualities the driver allows for the paper and preselects the one last used in the print dialog for it, otherwise the driver's standard.
- New models with tables: Canon PIXMA iP8750, iX6850, PRO-10S, imagePROGRAF PRO-2100, PRO-4100, PRO-2600; Epson XP-8700, XP-15000, XP-970, XP-8600, SC-P400, SC-P600, SC-P6000 to P9000, Stylus Photo 1400, 1390, R1900, R2880, R2400, R1800, 2200, Stylus Pro 3880 and 3800, L1800, L800, L805, L810, L850.

## v4.3.3-beta.15

**Charts print in the state your photos print in: on a Canon or Epson, ChromIQ now sends the chart the way Photoshop sends an image when Photoshop manages colours, and macOS no longer converts the chart's colours on the way (measured on 14 Canon and Epson models). Also: the neighbour check judges with 2 neighbours and only marks the patch that is off, with its own switch and two buffers; a failed Profile accuracy table fails a verification; perceptual and saturation verifications are judged on profile accuracy; Guided charts carry no stamp; the Verification box opens on the latest date; every patch card compares the patch with its neighbours; presets are counted From Profile Gamut too; and the preview's switch waits before it closes.**

### Fixed

- **macOS 27 changed every patch of a chart printed through the macOS print dialog** (phase 1 of the Canon investigation, 2026-10-08). The dialog route handed the chart over as "device RGB"; macOS 27 treats that as sRGB and converts it into the paper profile of the medium chosen in the dialog before the printer driver sees it. Measured with the same 23-colour test chart: on Canon Photo Paper Pro Platinum 22 of 23 colours changed (blue 0,0,255 reached the Canon as 25,54,254), on Epson Premium Glossy and Epson plain paper 21 of 23; only Canon plain paper came through unchanged. ChromIQ now reads the profile macOS will convert into, once the dialog has closed, and attaches exactly that profile to the chart, so the conversion changes nothing: 23 of 23 test colours reach the driver unchanged on both printers, photo paper and plain paper, and all 89 colours of a real one-page chart printed from the Print Chart tab. This is what ColorSync Utility's "Print as color target" does.
- **A Canon on photo paper ran its own colour processing on the direct route** (no dialog). ChromIQ said "Colour management: Off (forced)", but the job named no paper profile, and in that case the Canon driver tells the printer to apply Canon's own colour processing. The job now carries the medium's paper profile exactly as the Canon print dialog sets it (Photo Paper Pro Platinum 3, Matte Photo Paper 6, Baryta 10, and so on), and the chart is tagged with that same profile so macOS leaves it alone. On photo and fine art papers the printer's own processing is now off, as for a photo printed from Photoshop; on plain paper, cards and discs it stays on, because that is what a Photoshop print gets there too.
- **The "verified" colour check could not fail.** The dialog route compared its own settings with themselves. After every print, on both routes, ChromIQ now reads the job back from the printing system and says what it really carries in the Print Chart tab's status line ("Sent as job 96. The printing system confirms it carries application colour matching and the paper profile CN_PRO-300_G1_MattePhotoPaper-P.icc."). If the job differs from what ChromIQ sent, a window says which setting differs and that the sheet may not carry the chart's own colours.

### Changed

- **Preferences ▸ Measurement explains every neighbour-check control on hover** (beta 15 text pass). The neighbour check's checkbox shows its full help, as the strip test's does, and both buffer fields (label and box) say what the buffer is, which chart it is for and its default. Texts that had become untrue or incomplete were corrected: the hover card calls the value "your buffer", not "your limit"; the neighbour check's help says the card still compares on a verification or calibration chart; the Measure tab's help on red outlines names the neighbour check; the Verification box's tooltip says it opens on the latest date; the Print Chart help says a Canon keeps its own colour processing on plain paper, cards and printable discs, and that a Canon (and usually an Epson at Printer Default) prints at the quality its own dialog picks for the paper type; the printer tooltip names the exact-size PDF fallback for other printers.
- **A tooltip reused while it is shown is fitted to its new text.** Pointing straight from a long tooltip to another widget, the box kept the long one's size (measured: 460 x 565 px around four lines).
- **A Canon or Epson job carries what a Photoshop print carries, and nothing more** (Basti, 2026-10-08). Photoshop with "Photoshop manages colours" puts one key on a job (application colour matching); the printer's own print dialog adds the medium and its paper profile. ChromIQ no longer adds Canon's "No Color Correction", Epson's colour settings lock, ColorSync=None or the raster format hints to these printers' jobs. On the Canon they changed nothing the printer receives (measured byte for byte); on the Epson the direct route now sends the same colour settings the Epson print dialog writes for application colour matching (Off, No Color Adjustment). Other printers (HP and the rest) are sent the same job options as in beta 14; measured on a generic HP DeskJet queue and on a driverless (IPP Everywhere) queue, the data reaching the printer is byte-identical to beta 14's on both routes. The one difference for them: after a print, the status line now says what the printing system holds for the job. Linux and Windows print exactly as in beta 14 (the new job and the read-back are macOS only).
- **What "as Photoshop" means here** is the printer's settings, not Photoshop's image path. In a hand test (2026-10-08) macOS converted a Photoshop print to the Canon a second time, from the printer profile chosen in Photoshop into Canon's own paper profile, because the Canon driver makes its own paper profile the job's output profile; the Epson print was not converted again, because there the output profile is the one Photoshop chose. ChromIQ does not copy that conversion onto a chart: the chart reaches the driver with its own numbers.
- **The confirmation window says what the job will carry.** For a Canon or Epson, "Colour management" now reads "By ChromIQ, as when Photoshop manages colours", with the paper profile the job selects, and for a Canon whether the printer's own colour processing is off for that paper.
- The direct route sends a Canon or Epson an RGB chart as a TIFF (or the exact-size PDF, when that option is on in Preferences) with the paper profile attached, instead of first trying PostScript, which these drivers refuse.

- **The direct route now knows the paper profile of every medium on 14 Canon and Epson models, and learns any other model** (vendor tests and builder round, 2026-10-08). ChromIQ used to guess a medium's paper profile from its name, which matched what the printer's own print dialog chooses only on the PRO-300/310 and ET-8550/18100: measured on the real dialogs of 13 models, the guess was right for 31 of 76 media. A PRO-1000, PRO-1100 or PRO-200S on photo paper then still ran Canon's own colour processing, a PRO-100 printed with the wrong profile, and every Epson SC-P and Stylus Photo model got no paper profile at all. ChromIQ now reads the table the dialog itself reads, from the installed driver (Canon: the model's media database; Epson: the driver's own condition table), and ships the tables measured for the PRO-300, PRO-310, PRO-200S, PRO-1000, PRO-1100 and PRO-100 (whose table is not readable, so all 29 of its media were measured on its dialog) and the ET-8550, ET-18100, SC-P700, SC-P900, SC-P5300, SC-P800, Stylus Photo R2000 and R3000: 76 of 76 measured media now get the dialog's profile. The Epson colour settings are the ones each model's dialog writes, and never a value the printer's driver does not offer (the SC-P900 was sent a colour mode its driver does not have).
- **A model ChromIQ does not know is no longer guessed silently.** After a print through the macOS print dialog ChromIQ remembers, per printer model, paper type and quality, the paper profile the dialog chose, and the direct route then uses it for that paper type. Until then the Print Chart tab says before printing that it does not know which paper profile this printer's driver uses for the paper type, and offers to print this chart through the macOS print dialog (with the printer already chosen), to print anyway with the driver's standard setting for the paper profile, or to cancel. Printers with no paper profiles at all (generic, driverless, Xerox, Gutenprint) print exactly as in beta 14.
- **The read-back no longer holds up the window.** It runs in the background and gives up after ten seconds, saying the job could not be read back; the chart's profile is compared with the job's byte for byte, not by its name. When the only problem is that the chart could not be given the job's paper profile, the window now says exactly that.
- **The help texts say what ChromIQ really does.** The Print Chart tab's help, the warning under the print buttons, the printer tooltip and the two print options in Preferences no longer say that colour management is "disabled automatically, bypassing ColorSync" or that you must switch colour management off in the dialog by hand. They describe the two routes: the macOS dialog works with any printer (where the driver has paper profiles, its own dialog chooses one); the direct route knows the listed models or learns them, one paper type at a time; on plain paper a Canon keeps its own colour processing, as for prints from Photoshop. The confirmation window's rows (Orientation, Media size, Duplex and the rest) are now translated.

- **The direct route prints at the quality the printer's own dialog picks for the paper** (review 2, 2026-10-08). The print quality is part of the printer state a profile describes. The Print Chart tab has no quality control for a Canon, and ChromIQ sent none, so the driver's standard quality was used: on a PRO-1000 that printed Canvas, the fine-art papers, Photo Paper Plus Glossy II and Semi-gloss at another quality than the Canon dialog does. ChromIQ now reads the quality the dialog picks for each paper from the model's media database; it agreed with the dialog on all 120 Canon media measured on the real dialogs of the PRO-300, PRO-310, PRO-200S, PRO-1000 and PRO-1100. On an Epson whose quality is left at "Printer Default", the job now carries the quality the Epson dialog sets for the paper, read from the driver's own table (13 of 13 measured; for example "Quality" on Premium Glossy instead of the driver's standard "Normal"); a quality you choose in the tab is sent as before.
- Review 2 also: a damaged or hand-edited file of learned paper profiles no longer stops a print; a learned profile is only used while the installed driver still gives that number the same name (a driver update can renumber them); the file no longer keeps the queue's name. Several prints whose read-back each needs a window now show those windows one after another instead of stacked. After "Print Anyway" on a model ChromIQ does not know, the confirmation window no longer claims the printer's own colour processing is "as for prints from Photoshop".
- Review fixes before release: an Epson job on "Photo Paper Glossy" now selects the "Photo Glossy" paper profile, as the Epson print dialog does (it sent "None" on the direct route, and the dialog route showed a false "The print job is not what ChromIQ sent" window although every colour arrived unchanged). The read-back judges a job by the paper profile it really carries, and no longer reports an option sent as "true" or "false" as changed (CUPS stores those as a yes/no value). On a printer whose driver names colour profiles but whose profile ChromIQ could not read after the dialog, the status line no longer implies the chart was protected.

**Do I need to make my profiles again?** Measured on Basti's Epson ET-8550 profile of October (ChromIQ, Premium Glossy): it agrees with his March profile made with ColorSync Utility's "Print as color target" within ΔE00 2.3 on every primary and secondary, where a chart converted by macOS would differ by 8 to 56. That chart was not converted, and the profile does not need to be redone. A profile whose chart was printed through the macOS print dialog on macOS 27 with beta 14 or earlier was converted and should be made again; a Canon profile on photo paper printed on the direct route in beta 14 describes the printer with Canon's own colour processing on, which photos printed from Photoshop on that paper do not get.

### Changed (Knut's items and small fixes)

- **The preview's switch waits before it closes** (Basti). Leaving the small icon in the preview's top right corner no longer closes it at once: it stays open for half a second, and for as long as the pointer stays within a few pixels of it, so the "Paper white" button at its left end can be reached on a natural, curved path. Coming back cancels the close. The opening animation, the keyboard and the placement are as before.
- **A failed Profile accuracy table fails the verification** (Knut, #182). On a verification printed through its profile, the five figures of the Profile accuracy table (average, lowest 95 %, highest 5 %, maximum, and the 95th percentile, each against the profile's own prediction) now count towards the sheet's overall verdict: one of them over its limit makes the sheet FAIL. Before, the table had its own words and did not change the verdict.
- **Verifications printed with the perceptual or saturation intent are judged on the profile's accuracy** (Knut, #182, following industry practice: ICC White Papers 9 and 27, ArgyllCMS profcheck). Those intents change colours on purpose, so comparing the print with the original colours cannot pass or fail it. That comparison is now shown for information, with a note naming the intent, and the sheet is judged on its Profile accuracy table. Relative and absolute colorimetric prints are judged exactly as before.
- **Guided charts are printed without the stamp** (Knut, confirmed by Sebastian). Guided has no "Stamp settings down the right edge" control; until now every Guided chart carried the stamp anyway.
- **The neighbour check is quieter and sees more on small charts** (Knut, #182, method "B2+"). A patch is now judged as soon as 2 patches near it in colour have been read in other strips (was 3), and it turns red only when it is the patch that is off, further from its own expected colour than its neighbours are from theirs. A good patch next to patches spoiled by a blocked nozzle or a drying ink stays unmarked. Measured on Knut's real sheets: 24 suspects at the default instead of 35; on small charts twice as many patches can be checked. The hover card says "Checked again after each strip: a patch can turn red later, when patches near it in colour are read".
- **Two buffers for the neighbour check** (Knut, #182). Preferences > Measurement has "Buffer on a chart made with a pre-conditioning profile" (default 5 ΔE) beside "Buffer on a chart with estimated colours (most charts)" (default 10 ΔE). The chart decides which applies. If you had changed the earlier single buffer, your value is kept for both, so the check on pre-conditioning-profile charts does not become stricter without you choosing it; at the old default you get 10 and 5.
- **The strip test and the neighbour check are named, and the neighbour check has its own switch** (Knut, #182). The checkbox that read "When reading strips, only flag a patch that also stands out from its own strip" is now "Strip test: ..."; it never controlled the neighbour check, and switching it off can only add red outlines. The new checkbox "Neighbour check: flag a patch that does not fit the patches nearest to it in colour" switches the neighbour check: off with OK, its red outlines go at once, also during a measurement; on again, they come back, and what a re-read confirmed (yellow) or corrected (green) is kept. Both help cards say exactly what each does, needs and cannot do.
- **"Which presets can be used for verification?" counts each preset two ways** (Knut, #182). Next to the count with the preset's own colours there is now the count when the preset is filled From Profile Gamut, checked for every built-in preset before each release. 162 of the 189 built-in presets answer all 18 metrics that way; with their own colours none can, because only a chart filled From Profile Gamut prints its solid patches as they are.
- **The Verification box opens on the latest dated verification** (Knut, #182). With Run type Verification, choosing a run or switching to Verification selects the run's most recent dated verification, so its measurement shows on the Measure tab at once; "New verification" is selected only when the run has none. Selecting a dated verification asks nothing: "This chart already has a measurement" no longer opens on a mere selection (it still opens when you arrive at the Measure tab), and the questions before measuring into a date that holds readings, or changing a measured chart, are unchanged.
- **Every hover card compares the patch with its colour neighbours** (Knut, #182). Under "Measured", the card says how much further from (or closer to) its expected colour the patch is than the 2 to 4 patches nearest to it in colour are from theirs (the median), flagged or not, so a patch slightly off can be told from a good one. On verification and calibration charts the card shows the same comparison, but the neighbour check outlines nothing there.
- **Ukrainian: "paper white" is "білизна паперу" in 55 more texts** (help texts, report notes, Preferences), where it read as "white paper".

### Fixed (review of beta 15)

- A report saved by an earlier beta, whose verdict did not count the Profile accuracy table, keeps the table's earlier note, so it never claims that a failed figure there failed the sheet.
- "Save as defaults" pressed in Guided no longer switches off Manual's "Stamp settings down the right edge".
- The presets window's two count headings are on two lines, so the preset names are no longer cut short; a built-in preset without a current certificate reads "Unknown" instead of "Built-in presets only".
- The preview's switch closes when the pointer rests near it over another window.
- The Verification box shows a selected date as the date ("2027-01-07 11:00"), not "Overwrite 2027-01-07 11:00": choosing a date to look at it is not an overwrite, and measuring over a date that holds readings is still asked about at Start Measurement. The date is no longer cut off in the bar: when the bar is short of room, the Run box gives way first.
- A changed neighbour buffer from beta 14 or earlier now carries over to both new buffers.
- The hover card's line "Checked again after each strip: a patch can turn red later, when patches near it in colour are read" is broken over three lines, so the red card keeps its usual width (it was about 500 px wide in every language). The words are unchanged.
- Translations of the new texts corrected in German, Dutch, Spanish, French, Italian, Norwegian, Portuguese, Swedish and Ukrainian (the rendering intent called by each language's usual name, the neighbour comparison's lines).

### Fixed (on-screen sweep of beta 15)

- **"Which presets can be used for verification?" shows the preset names again, and more of them.** The two count columns are headed "Own colours" and "From Profile Gamut", hold "16 of 18", and are only as wide as that; one line beside "Sort by" says that both count the metrics a chart answers, with the full explanation on hover (it was a four-line box over the list). Every preset name has its full name as a tooltip. Measured on screen at the window's size of 1179 x 730: names cut 6 in English and 21 in German (were 125 and 161; beta 14: 17 in English), rows shown 20 and 19 (were 14).
- **The main window fits a 13" MacBook Air.** Its smallest width followed the width it already had (the tab bar asked for its current width as its minimum), so a window at 1470 points could not be made narrower than 1474. It is now 900, as intended.
- The question for a printer model whose paper profiles ChromIQ does not know shows its title, "ChromIQ does not know this printer’s paper profiles yet", as the other questions do.
- Ukrainian: the credits say "Стало можливим завдяки Knut Georg Larsson" ("Made possible by"), and "Побудовано на ArgyllCMS" ("Built on"); both had read "Створено" ("Created").

## v4.3.3-beta.14

**The chart preview can show the paper's own tone: "Simulate paper white" in the preview's switch.**

### Added

- **Simulate paper white in the chart preview** (Basti, 2026-10-08). While the preview of Create Chart, Print Chart or Measure shows a page as on paper, hovering the small icon in its top right corner now also opens a "Paper white" button, like Photoshop's Simulate Paper Color. Ticked, the page is shown with the paper in its own tone, as the run's profile describes it (absolute colorimetric), so a cream or bluish paper looks cream or bluish and every colour sits on it as on the sheet; the page's blank margin and the frame round it take the same paper colour. Unticked, the paper is shown as white, as before. The button only switches the paper white, never the view, and is not there while the preview shows device values or before the run has a profile. A verification chart printed through the profile is still converted exactly as the print converts it; only the last step, from the paper to the screen, changes. ChromIQ remembers the choice for all three tabs; it starts off. With the keyboard, Tab from the switch to the button and press Space. Switching back and forth is instant once a page has been shown both ways, kept in memory only, and nothing printed changes.
- When the preview is too narrow for the button and the whole "As on paper" beside it (the splitter pulled far to the right, or a long language), the switch leaves the button out rather than open past the image or shorten its words to a letter; widen the preview to reach it again. The keyboard help names the keys in your language ("Tab · Leertaste").

### Changed

- **Ukrainian: "paper white" is now "білизна паперу" throughout the short labels** (the Paper white button, Simulate paper white in the soft-proof tool, and the report's paper white headings), as Russian has it. Before, it read as "white paper", and two labels were cut off or ungrammatical ("Відносно паперу біл").

## v4.3.3-beta.13

**Fixes for small screens: the preview's switch on the Print Chart tab sits in the right place from the start, Preferences fits a 13" MacBook Air, and the "Approximate colours" note no longer jumps over the controls when the window is resized.**

### Fixed

- **The preview's switch sits in the right place on the Print Chart tab from the start** (Basti, 2026-10-08). On first opening the Print Chart tab, the small paper or screen icon in the preview's top right corner sat 13 px too high, on the "PRINT PREVIEW" heading, and only moved to its place after a click. The preview's heading grows by the chart's name once the tab is on screen, which moves the image down after the icon had been placed. The icon now follows the image itself, so it is in the same place on Create Chart, Print Chart and Measure from the first moment, at any window size.
- **Preferences fits a small screen** (Basti, 2026-10-08, a 13" MacBook Air). The window opened at a fixed minimum size taller than such a screen's usable area, so its top touched the menu bar and OK and Cancel were just below the bottom of the screen. It now never opens larger than the usable part of the screen (without the menu bar and the Dock or taskbar), less a small margin, and is placed fully on it; the pages scroll inside it and the button row always shows. On a larger screen it opens at the same size as before.
- **Preferences dragged to a smaller display can be made to fit it** (beta-13 review). Opened on a large display and dragged to a 13" one, the window kept the large display's minimum size, so it could not be made small enough to show OK and Cancel. Moving it to another display now lowers that minimum to the new screen and shrinks the window if it is too tall.
- **The "Approximate colours" note on a preview stays at the top right of the image** (beta-13 review). It is placed there when it appears (since #125, so it never covers the controls below the preview), but any resize of the window moved it to the bottom right of the preview, over "Page 1 / 1" and the panel below. It now stays on the image, like the preview's switch.

## v4.3.3-beta.12

**A verification printed through its profile is judged against the right colours, with a new Profile accuracy table; Knut's re-read rules (green, yellow, red) are complete; the chart preview shows the sheet as it will print, with a switch (or ⌘Y / Ctrl+Y) to the raw device values; the computer stays awake while you measure; built-in presets no longer switch the stamp on, and a new target starts with it off.**

### Added

- **The computer stays awake while you measure** (Basti, #182 6015495063). While a measurement is running, neither the display nor the computer goes to sleep, also during long pauses between strips. As soon as the measurement ends, however it ends (finished, failed, stopped, or ChromIQ closed), your normal sleep settings apply again. On macOS ChromIQ uses the system's own caffeinate, tied to ChromIQ so it can never be left running; on Windows the system's execution-state setting; on Linux systemd-inhibit where it is installed.

### Changed

- **"Which presets can be used for verification?" knows its answers at once** (#182, Knut 6045500910). Every built-in preset now ships with a certificate of how many of the metrics its chart can answer, so the window and the check when you choose Verification no longer lay the preset's chart out first. Your own presets get a certificate the first time they are checked, kept in ChromIQ's settings folder; it is made again when you change the preset, and removed when you delete it. A certificate made by another ChromIQ version, or for a preset that has changed since, is never used.
- **A verification printed through its profile is judged against the right colours, and its profile is judged too** (#182, Knut 6045500910; Basti 6022393918). The Measurement Report compared such a sheet with the chart file's own colour estimate, which is not the sRGB the print was converted from (its blacks are lighter: up to ΔE00 6.9 apart), and decided which colours the printer can reach in absolute colorimetry, although the sheet was printed and judged relative to its paper. Now the colour figures compare every colour inside the profile's gamut with the colour the sheet was converted from (for example sRGB.icm), with the gamut tested in the print's own intent; the colours beyond the gamut are still listed but never fail a limit. A new "Profile accuracy" table also compares every patch with what the profile predicts for the ink amounts that were really printed, with the same limits. Basti's verification of 6 October now reads average 0.77 and maximum 3.66 within the gamut (was 1.50 and 5.27), and the profile itself average 0.51, maximum 2.13. Sheets printed raw, such as a From Profile Gamut chart, are judged exactly as before.
- **"Stamp settings down the right edge" is off on a new target** (#182, Knut 6045500910). A chart target with nothing stored used to open with the stamp on, so a new verification chart came out with the settings printed down its right edge unless you unticked it. It now opens with the stamp off. A target that already has the stamp stored keeps it, and if you saved your defaults with the stamp ticked, a new target follows your saved defaults.
- **A re-read is compared with every earlier reading of the patch, as Knut ruled** (#182, Knut 6045500910). For a patch outlined red because it reached your limit: a re-read that reads the same colour as before (within ΔE 3) is yellow, as before. A re-read that is past the limit again but clearly different, higher or lower, stays red, and its card now says so: "Red outline: the readings do not agree / ΔE*ab 150.4 now; before: 120.3 / The two readings are not similar, / and both are past your limit 95.0. / Read it again: a reading that matches / one of them shows which value is real." Similar patches and a learned colour range no longer turn such a patch yellow, because one of its readings is a misread. A third reading that matches ANY earlier one, not only the one just before it, is yellow with the usual card: Basti's J28 read 69.5, then a misread of 150.4, then 69.7, and is now yellow instead of staying red. A re-read under the limit after a reading past it is green, also when the two readings are close (96, then 94, at a limit of 95).
- **A preset chosen in the From Profile Gamut module gives the chart its layout, not its colours** (Basti, #182 6036695078). On a verification, picking a built-in preset in From Profile Gamut used to build that preset's own patches, which are made for profiling, and left "Colours to test" where it was. Now the preset only lays out the page (paper, patch size, strips, margins), "Auto, fill the pages" is switched on, and the chart is filled with colours from your profile's gamut plus the 8 cube corners: the A3 Plus 616-patch preset gives 608 colours + 8 corners. Picking a preset in Manual, or for a profiling chart, works as before.
- **The chart preview looks the way the sheet will print** (#182, Knut 6045500910, Basti 6045468325). Create Chart, Print Chart and Measure painted a chart's ink amounts straight onto the screen as colours, so the chart looked lighter and brighter than the paper (on Basti's verification chart 5.5 L* lighter on average, 20 at the worst). Once a run has a profile, the preview now shows the chart through that profile, the way the printer lays it down: a profiling chart and a From Profile Gamut chart as they are printed (raw), and a verification chart printed through the profile converted exactly as the print converts it first. Which way a verification chart prints comes from the Print Chart tab's Colour row, and once it has been printed from its print record. A small label in the preview's top right corner says what you see: "As on paper, via the run's profile", "As on paper, printed through the profile", or "Device values, no profile yet" before there is a profile; hover it for the details. The paper is shown as white. Each page is worked out once and kept, and nothing about what is printed changes.
- **The preview's indicator switches between "as on paper" and "device values"** (Basti, 2026-10-08). The small label in the chart preview's corner is now just an icon, a sheet of paper or a small screen; hover it and it slides open to say what you see ("As on paper", "Device values") and what a click does. A click, or ⌘Y (Ctrl+Y on Windows and Linux, the key Photoshop uses for Proof Colors), switches the preview of Create Chart, Print Chart and Measure between the chart as it will print and the ink amounts in the file shown as screen colours. ChromIQ remembers the choice. Before a run has a profile the indicator shows the screen and a click does nothing. Switching is instant once a page has been shown both ways, and the preview is now worked out in memory, about twice as fast as before and with exactly the same pixels, leaving no files behind. Nothing printed changes.
- **"Strip Read Quickly" allows a little room** (Basti, #182 6001610646). A strip read up to 2 % faster than your instrument's limit (8 ms a patch at 400 ms, about a fifth of a second over a 28-patch strip) no longer brings up the Re-read / Continue window or the slow-down sound; it is reported as close to the limit instead. Basti's strip, 398 ms against 400, was within that. The reading time is measured on the computer's clock between the instrument's ready beep and the strip arriving, and each of those passes through the reading engine and the app's event queue first, so 2 % is about what the clock itself can be off. A strip read faster than that is still warned about exactly as before.

### Fixed

- **The lower reading-direction arrow in the Measure tab no longer covers the bottom row of patches** (Basti, #182 6001610646). When you read strips in both directions, the second arrow now sits just below the patches, in the chart's bottom margin (where it may cover the help marks printed there), and is made shorter when that margin is narrow. Only a chart with almost no paper under its patches keeps it at the sheet's bottom edge.
- **Every built-in preset switches "Stamp settings down the right edge" off** (#182). Most presets did not say anything about the stamp, so a chart built from one kept whatever the box held, and on a new target that is on: Basti's A3 Plus 616 verification chart came out with the stamp, and on the CR30 hexagon charts the stamp ran over the patches. All 189 built-in presets now set it off, as they were designed. Your own saved presets keep their setting.
- **A verification with no colour inside the profile's gamut no longer fails on the colours outside it** (#182, beta-12 review). The colours beyond the gamut are never judged against a limit, but when not a single patch of the sheet lay inside the gamut, the report judged all of them anyway, and the sheet failed. Its colour-accuracy and evenness rows now say "no patch of the measured chart lies inside the profile's gamut" and judge nothing.
- **A corrected misread turns green even when the re-read was still under suspicion** (#182, Basti 6002595728). A patch outlined red whose re-read was fine stayed red, and later lost its outline without ever turning green, when the neighbour check still suspected the re-read because the strips around it had not been read yet (Basti's AA5 and AA16). ChromIQ now remembers that the re-read read a different colour, and turns the patch green as soon as nothing flags it any more. Reading the misread colour again cancels that.
- **Japanese and Chinese call the pre-conditioning profile by one name.** The Create Chart field said 前処理プロファイル / 预处理配置文件 while the button next to it, the targen row and the newer texts said プレコンディショニング / 预调节. Every pre-conditioning text now uses the second, the term the rest of each translation already used.
- **Texts that send you to a tab name it as the tab bar does.** Polish said "Drukuj wzorzec" and "Pomiar" for the tabs "Wydrukuj wzorzec" and "Zmierz"; Russian, Ukrainian and Dutch named the Build Profile and Measure tabs by other words than their titles. All 13 languages were checked.
- **"Go to the Build Profile tab" names the tab as the tab bar does.** After a measurement, the button and the text that send you on to tab 4 took the name of the Build Profile BUTTON, which in Russian, Ukrainian and German is not the tab's title (Russian said "Собрать профиль" for the tab "Сборка профиля"). More tab names in Polish, Russian, Ukrainian and Dutch texts were corrected too, among them some still in English in Ukrainian.
- **The highlighted button of a window no longer loses a letter at each end.** The recommended button is drawn in bold, but its width was worked out for regular type, so a long label was cut at both ends, and in the "taking longer than usual" window it also ran under Cancel (seen in Russian and Ukrainian).
- **The "taking longer than usual" window only talks about what your chart uses.** During a chart built without a pre-conditioning profile (a plain CMYK chart, for example) it spoke of pre-conditioning profiles and refinement charts; it now explains the slowdown and the faster layout without them. A chart built with a profile shows the same text as before.
- **A chart that targen could not build shows targen's whole message.** The window quoted only "targen: Error -", because ArgyllCMS writes its message in two pieces; it now quotes the sentence that follows too.
- **The true-colour preview of a CMYK chart leaves no files behind, not even after a crash.** Its converted pages were kept in a temporary folder until ChromIQ quit, so a crash or Force Quit left that folder on the disk. They are now kept in memory, and a folder left by a ChromIQ that was killed in the middle of a conversion is removed the next time ChromIQ converts a page.
- **The chart preview prepares the other pages once, not once per tab.** Create Chart, Print Chart and Measure each started their own background work to make the chart's pages ready "as on paper", for the same chart. They now share one, which saves processor time on a large chart; switching the view is as fast as before and the pages look exactly the same.

## v4.3.3-beta.11

**A new neighbour check outlines misreads the limit cannot see, a misread corrected by a re-read turns green, verifications get their own limit (ΔE 10), charts made with a pre-conditioning profile get ΔE 20, the help says what the limits are for, charts look the same on every computer, and Create Chart no longer fails at an ink limit of 300.**

### Added

- **The neighbour check: a misread the limit cannot see is outlined red** (#182, Knut 5983470377 answer 5, 5983725218 and 5984174575). On a profiling chart, with estimated colours or made with a pre-conditioning profile, each patch is compared with the 3 or 4 patches nearest to it in expected colour that were read in other strips. When its reading is further from theirs than their expected colours are, by more than ΔE 10 (median), it is outlined red, even far below the limit, and its card says why with the numbers: "Its reading does not fit the 4 patches / nearest in colour, read in other strips: / it is ΔE 12.4 further from their readings / than the expected colours are (your limit 10.0). / Probably a misread." Read it again: the same colour twice turns it yellow. Only its own re-read does that: similar patches and a learned colour range, which can turn a patch over the limit yellow, do not clear a neighbour suspect, also when it is over the limit as well. It is judged again after every strip and patch and when a measurement is opened, and never flags a patch for lack of comparisons. Not on a verification or a calibration chart. On Knut's and two inkjet profiling charts (5,323 patches) it outlines 35 good patches (0.7 %) and catches most single glitches and every strip read out of step.
- **Preferences ▸ Measurement: "Flag a patch that does not fit the patches nearest in colour by more than:"**, default ΔE 10 (Knut 5983725218). Changing it and pressing OK outlines the preview again.
- **The closing window of a measurement sums up the suspected misreads** (Knut 5983470377): the patches the neighbour check still outlines red, those a re-read kept as real, how many patches could be checked, and, when "Was a strip read twice?" ran, which strips it asked about and what you answered. Under the reading times, on profiling and calibration measurements; never on a verification.
- **Green outline: a misread corrected by a re-read** (#182, Knut 5984277558). A patch that was outlined red, by the limit or by the neighbour check, and whose re-read now fits is outlined green, and its card says: "Green outline: corrected by a re-read / The first reading (ΔE 58 off) / did not fit; the new one does. / It replaces the misread." The closing window adds "2 misreads corrected by a re-read: patches Y6, AE8." Green is kept with the measurement and shown again when you open it; reading the patch once more with a reading that is outlined again ends it. On verifications too (the card only; their closing window has no misread summary). The overlay help, the hover help and Preferences ▸ Measurement explain it.

### Changed

- **A verification measured against its profile's prediction has its own limit, ΔE 10** (#182, Knut 5983470377: "yes, 10, and own threshold row"). Preferences ▸ Measurement, "Flag a patch when its colour error reaches:", has a third row, "on a verification judged against its profile". It is used exactly when a verification chart ChromIQ printed is compared with what the run's profile predicts for it; until now such a chart took the limit for a chart made with a pre-conditioning profile (30). The strip option still does not apply to it. A verification that falls back to the chart's estimate keeps the limit its chart names. Nobody's earlier limit is carried into the new row. The help and the defaults line say so. Translated in all 13 languages.
- **The help says what the red-outline limits are for** (#182, Knut 5983733592). In Preferences ▸ Measurement and in the Measure tab's hover help, one paragraph now explains that the red outline is there to catch misreads so you read the patch again, not to mark colours your printer cannot reproduce (a re-read or similar patches turn those yellow), and why each limit sits where it does: 95 for estimated colours, which are far from any real print (the strip check and the neighbour check do most of the misread hunting there), 20 for a chart made with a pre-conditioning profile and 10 for a verification, whose expected colours are close to what the printer should print. Translated in all 13 languages.
- **The limit for a chart made with a pre-conditioning profile is ΔE 20, no longer 30** (#182, Knut 5983470377: "If your tests indicate 20, then use it"). It applies to charts whose file carries ArgyllCMS's ACCURATE_EXPECTED_VALUES, which targen writes only when it is given a pre-conditioning profile (a chart made after "Use as pre-conditioning profile", or with Manual targen -c). If you never changed it, you get 20. A value you chose is kept, except 30: a stored 30 cannot be told apart from the old default, which Preferences saved along with everything else, so it becomes 20 too; set it back if you meant it.
- **Charts made with a pre-conditioning profile are called that** (#182, Knut 5984174575). The charts whose expected colours are accurate (targen -c; the chart file carries ACCURATE_EXPECTED_VALUES) were called "a chart made from a profile", which reads like a FROM PROFILE GAMUT chart. The Preferences ▸ Measurement row and its tooltip, the limits help in Preferences and in the Measure tab, and the hover card's limit name now say "made with a pre-conditioning profile", in all 13 languages. FROM PROFILE GAMUT charts and verifications judged against their profile keep their names.
- **Purple is part of blue** (#182, Knut 5983470377). The colour ranges a yellow outline learns from no longer have a purple/violet range: blue now runs from 240° to 325° and magenta stays. On Knut's charts, re-read in full, the patches that were purple now learn from the blue ones, which saves re-reads (at limit 50: 16 → 14, 20 → 15 and 12 → 10 on his three charts) and leaves no patch red that was not before.
- **A verification whose profile is newer than the print says so on its hover card** (#182, Knut 5983480953). When the run's profile was made, or changed, after the verification sheet was printed, ChromIQ cannot use the profile's prediction for that print and compares with the chart's own estimate instead, but the card still used the profiling wording that ends "keep it for the profile". Its red card now says "Far from the chart's estimate. The profile was made after this sheet was printed, so its prediction is not used. Either a misread, or a real difference: read it again to find out." (Knut's approved wording), and "Same value after a re-read: it is real: the print differs from the chart's estimate here."; a yellow card says "A real difference from the chart's estimate, not a misread." Translated in all 13 languages.
- **Charts come out the same on every computer** (Basti, 2026-10-05). How ChromIQ spaced the letters of a chart's labels and text depended on whether a text library (FriBiDi) happened to be installed on the computer, so the same chart could come out a fraction of a millimetre different on two Macs. It now always lays text out the same way, the way most computers already did. On a few Macs the label spacing changes very slightly, and on a chart that sizes its patches to fit the page a patch can come out a hundredth of a millimetre different. Charts already printed and measured are not affected.

### Fixed

- **Windows: renaming a project only by upper/lower case renames its folder too** (found by ChromIQ's new test runs on Windows). The folder kept its old spelling.
- **Create Chart no longer fails with an ink limit of 300 and grey steps** (F-10, #182 5985477496, found by the profile-engine research). ArgyllCMS 3.5.0 targen stopped with "ofps: assert" (or "Failed to re-seed the voronoi") whenever a fixed patch sat on a corner of the device cube exactly at the ink limit: ticking Total Ink Limit (it starts at 300) on a CMYK chart and setting Grey Axis Steps above 0 was enough, and so were single-ink steps at 100, and cube or surface grids (-m, -M, -b) at 100, 200 or 300, on RGB and CMY too. In exactly those cases ChromIQ now hands targen the limit plus 0.1 (300.1), which keeps every patch you asked for, and the log says so. Your setting, the command stamped on the sheet, and the chart's recorded ink limit (and so the profile's colprof -l) keep the value you chose. Any other limit (250, 320, ...) goes to targen unchanged. A limit below 100 with single-ink steps still fails in targen, for a different reason.

## v4.3.3-beta.10

**Red cards say exactly why a patch stayed red, a colour whose reading lands where its confirmed patches' readings did turns yellow, a verification's card speaks of the profile's accuracy, an unplugged instrument no longer floods the log, Build Profile offers only what colprof accepts, and three Windows/Linux fixes from ChromIQ's new test runs on those systems.**

### Fixed

- **An instrument unplugged during a measurement no longer floods the log.** Knut's beta-8 logs held about 255,000 copies of `icoms_usb_transaction: ReadPipeAsync failed with 0xe00002c0` from one minute (Argyll's USB layer repeating itself until the run was stopped, and every line logged twice), which pushed the rest of the session out of the five log files. Identical lines are now collapsed where the tool's output enters ChromIQ: the line and its first three repeats are shown as before, the rest are counted, and a line such as `[ChromIQ: the line shown above came 127496 more times, not shown]` reports them, at most once every five seconds while it goes on and once when it stops. Engine events and lines that differ in any way (profile checks, progress) are never collapsed. The disconnection is reported exactly as before, because the first line still reaches everything that reacts to it. Replaying 127,500 such lines: 1.9 s and 29.3 MB (258,740 log lines) before, 0.08 s and 16 log lines after.
- **The collapsed-line summary is no longer read as one more of the line.** It quoted the line word for word, so anything in ChromIQ that reacts to that line (the unplugged-instrument check, for one) counted the summary as another occurrence. The summary no longer quotes the line (it was shown word for word just above it), so nothing that searches the tool's output matches it, and it is plain text that can be searched and copied. Two lines flooding in turn share one summary. A single hidden repeat is now shown as the line itself instead of "came 1 more time", and the first summary of a flood no longer comes after a single repeat because the run had been quiet for a while. A flood that ends because the tool goes quiet is now summed up two seconds later, instead of only when the next line arrives (which could be minutes later), and always before the run's end is reported.
- **Build Profile no longer offers an illuminant that stops the build** (D-10, Basti 2026-10-04: every control with the profile engine off offers only what ArgyllCMS colprof accepts). The Illuminant (-i) and FWA (-f) lists in Guided and Manual offered "D65M2 (D65 with UV filter)", which colprof 3.5.0 does not know: it printed its usage text and stopped, and no profile was built. D65M2 is gone from both lists. A D65M2 remembered from before (saved defaults, a preset, a target's settings) is read as D65, and the log says so.
- **Linux: the measuring helper ends when a measurement ends** (found by the new test runs on Linux). It kept waiting after a measurement was saved or stopped, so anything waiting for it waited until it was killed.
- **Windows: a read-only profile or measurement is repaired too** (found by the new test runs on Windows). The repair was skipped in silence when the file was read-only.
- **Linux: the folder diagram on the File Structure help card lines up** (it asked for a monospace font Linux does not have).
- **Windows: the release ships the same data files as macOS and Linux.** The Windows build changed their line endings on the way.
- **Dark Region Emphasis (-V) stops at 3.0**, the most colprof accepts (it refused 3.1 to 4.0 with its usage text). A remembered value above 3.0 becomes 3.0, and the log says so. The same holds in the Advanced settings of "Build profile with scanner or camera", which also runs colprof, and every colprof build clamps a stored value it is handed.

### Changed

- **A red patch in a colour range that has learned says why it stayed red** (#182, Knut 5982206917). Its hover card said only "This range has learned, but this one is off in a different way." It now names the test that ruled the patch out against the confirmed patches of its range, with the numbers: its error is smaller ("ΔE 63.8 to 64.3 here, ΔE 74.8 to 92.4 on its confirmed patches, at most ΔE 10 smaller allowed"), it points another way ("ΔE 15 to 27 sideways, at most ΔE 10 allowed"), or it stands out from its strip more. When one test does not rule out every confirmed patch, the fewest tests that do are named. Nothing about which patches are red or yellow changes. Knut's O7 at limit 60 now reads "one's error is smaller: ΔE 64 here, ΔE 75 to 92 on its confirmed patches". Knut kept the "smaller" test (5982600086), with the waiver below. Translated in all 13 languages.
- **A red patch whose reading lands where its confirmed patches' readings did turns yellow** (#182, Knut 5982600086 approving 5982339631). Knut's O7 was red only because its error was more than ΔE 10 smaller than its range's confirmed patches'. But a printer that cannot reach a colour lands its readings at the same place, the edge of what it can print, so a less vivid colour asked for has a smaller error and the same reading. The "as large or larger" test stays, as Knut wanted, but is waived when the patch's measured colour is within ΔE 15 of a confirmed patch's measured colour; the other two tests (the same direction, not standing out from its strip much more) still apply. On Knut's 1944-patch chart with his re-reads: red 4 → 0 at limit 60 (O7, J25, BG5, Y27 turn yellow), 10 → 3 at 50, 19 → 6 at 40. In the replay with injected misreads (out of step, wrong strip, smudge; 40 trials each, limits 60 and 50) not one misread more turns yellow. The yellow card of such a patch says "Its reading landed where its confirmed patches' readings did."; a red "smaller" card now also says that its reading did not land near theirs, and how far away it was ("ΔE 18 to 31 away, at most ΔE 15"). Translated in all 13 languages.
- **A verification's hover card speaks of the profile, not of what the printer cannot reach** (#203, Knut 5982702169). On a verification measured against the profile's prediction, a highlighted patch is a check of the profile's accuracy, yet its card said "Either a misread, or a colour this printer and paper cannot reach" and "Keep it for the profile", though a verification never goes into a profile. Such a card now says "Far from what the profile predicts. Either a misread, or a place where the profile is inaccurate." (red), "A real difference, not a misread: the profile does not predict this colour well here (or the printer has changed since the profile was made)." (yellow), "Same value after a re-read: it is real, and counts against the profile's accuracy.", and "The profile is off in the same way here" on a learned card. Profiling cards are unchanged. Wording approved by Knut (5982788316). Translated in all 13 languages.
- **The red and yellow help says exactly when a yellow outline holds.** A patch confirmed by a re-read is no longer "never forgotten": the help now says the confirmation is kept when you change the limits, and ends only when you read that patch once more and the new reading is not outlined or gives a different colour. The "learned from its colour range" rule now names, in the hover help and in Preferences alike, that the patch must be off in the same way as a confirmed patch of its range and must not stand out from its strip much more than that patch did. Translated in all 13 languages.

## v4.3.3-beta.9

**Similar patches in different strips confirm each other, so a colour your printer cannot reach turns yellow without re-reading every strip; a colour range learns at three confirmations, however close; the outlines follow a changed limit at once; Check & Refine judges every patch through the profile, whatever its outline; the help explains red and yellow everywhere; and the Check & Refine window fits smaller screens.**

### Changed

- **Similar patches confirm each other, like a re-read** (#182, Knut 5979886227). Two patches with a red outline turn yellow together when they were read in different strips, were expected to be nearly the same colour (less than ΔE 6 apart) and are off in the same way (their errors agree within ΔE 10). A misread does not repeat itself like that in two separate passes of the reader; a colour the printer cannot reach does. Patches of one strip never confirm each other, because one smudge or one slipped strip can make several of them wrong alike. On Knut's 1944-patch chart at the default limit, all 18 red patches (the sRGB blue corner) are now confirmed without a single re-read; at ΔE 50, 10 of 129 stay red where his 27 re-reads left 61. The hover card says "Yellow outline: confirmed by similar patches" and names them. Confirming by a re-read works as before.
- **A colour range learns at three confirmed patches, with no ΔE 6 spacing between them.** This retracts the beta-8 note that "the four magenta patches are the same corner colour (all within ΔE 4.7), so they count as one": Knut ruled that wrong, and they now count as four. Confirmations by a re-read and by similar patches count together. A patch judged "like" a confirmed one still never confirms anything itself. The beta-8 card lines "Patches closer than ΔE 6 in colour count as one confirmation ..." are gone with the spacing.
- **The outlines follow a changed limit straight away.** Closing Preferences with OK, or coming back to the Measure tab, judges every outline again from the measurement and the current limit, while the overlay is shown and no measurement runs. Lowering a limit can turn a pair of similar patches yellow; raising it turns them back.
- **Check & Refine is no longer influenced by red or yellow outlines at all** (#182, Knut 5980560281). Its purpose, in Knut's words: it checks the measurement through the built profile, and every high error it finds is used for the refinement recommendations. So a patch confirmed by a re-read or by similar patches is now offered for re-measuring like any other patch above the limit, and the window's "Not offered again, because ... already confirmed" line is gone. This reverses the beta-7 change "Patches a re-read already confirmed (yellow) are not offered again by Check & Refine". The confirmed patches are still remembered for the Measure tab's outlines.
- **The help says plainly what red and yellow mean** (#182, Knut 5980576263). Red: the reading is far from what the chart expects and may be a misread, so read it again. Yellow: the difference is real (confirmed by a re-read, by similar patches in other strips, or learned by its colour range), so keep it and do not read it again. The help of the overlay box, "Each patch shows", "Show patch values on hover", Preferences ▸ Measurement and the Getting started card all say so, together with what the limits do, that the outlines are worked out again when the limits change, and that Check & Refine judges on its own. Every red hover card now says "Read it again to find out.", every yellow one "No need to read it again." The Preferences help and the hover help still described the ΔE 6 spacing removed earlier in this beta; corrected.

### Fixed

- **Check & Refine's result window fits smaller screens** (Basti). With many strips listed it grew to the full height of its text, taller than a 13-inch MacBook or a 1366x768 laptop, could not be made smaller, and its buttons fell off the bottom of the screen. The window now never grows taller than the usable part of its screen (without the menu bar, a visible Dock or the taskbar): the grade and the numbers stay at the top, the buttons at the bottom, and the strip lists between them scroll when they do not fit. On a screen with room it looks as before, with no scroll bar.
- **Raising the flag limit no longer forgets a re-read confirmation.** A patch confirmed by a re-read that a higher limit no longer flags lost its confirmation, and a measurement resumed in that state saved the loss. The confirmation is now only hidden while the limit hides it, and comes back when the limit is lowered.

## v4.3.3-beta.8

**A wrongly read strip is set aside until you read it again, ⌘Q / Ctrl+Q quits, the calibration help now says correctly when to use Apply Calibration, and a verification's progress bar no longer drops to 0 % when it is finished.** Fixes for Knut's beta-7 findings (#182) and for a forum report.

**For ajaytanna (printerknowledge.com):** a calibration chart is always printed in order, on purpose: each ink's ramp sits on its own strip. The "Randomise patch order" box is now greyed out for a calibration chart, and its tooltip says why. Profiling charts still randomise. With **Apply & Embed (-K)** you also click **Apply Calibration** after Build Profile, because colprof never puts the calibration into the profile. Our help text said the opposite and is corrected.

### Fixed

- **⌘Q quits ChromIQ on macOS, Ctrl+Q on Windows and Linux** (Knut, #182 5973222284). ChromIQ had no quit shortcut of its own, so ⌘Q was left to the app menu macOS gets by default, and it did not quit for him. Quitting now has its own shortcut, and Windows' own Alt+F4 works as before. Every way of quitting goes through the window's close, so a running measurement is asked about first, exactly as the close button asks. The keyboard shortcuts card (in Help and when printed) lists the quit keys in each system's own words: ⌘Q on macOS, Alt+F4 and Ctrl+Q on Windows, Ctrl+Q on Linux.
- **ChromIQ can always be closed, and says so in its log when it is not** (Knut, #182 5973449121). Once neither the window's close button nor quitting closed ChromIQ, and the log said nothing. Measured since: while any window that waits for an answer is open, a click on the main window's close button is dropped before ChromIQ hears of it, so a forgotten or hidden window kept the app open in silence. Quitting now closes such a window first, the log names every such window as it opens and every reason a close is refused, and a step of closing down that fails can no longer keep the window open.
- **Profile Description is one field in Guided and Manual** (Knut, #182 5973177088). Deleting the text in Guided gave the automatic name back there but not in Manual, and deleting it in Manual did not give it back at all. The two modes now show one Profile Description, and the manufacturer, model and copyright fields with their switches are shared the same way. Emptying the field in either mode always brings back the automatic name.
- **The Calibration complete window at the start of a measurement lists every key** (Knut, #182 5971383600). After the calibration that starts a resumed strip measurement, the window showed only two key hints, far apart at its bottom, while the window after a K calibration listed all of them. It now shows the same key list (f, b, n, K, d, Esc / q).
- **"No instrument found" tells the truth when no instrument is connected** (Knut, #182 5969949735). When ChromIQ refuses to start because nothing is connected, the window came after a second and still said the instrument "has not replied for 5 seconds" and suggested turning off "Faster instrument connection". That case now has its own plain text: no measuring instrument is connected; connect it and press Start again. The original window is unchanged for an instrument that really does not answer.
- **The calibration help now says when to use Apply Calibration** (Basti). It said a chart made with the calibration applied to its patches (-K) needs no Apply Calibration afterwards. ArgyllCMS says the opposite: colprof never puts the calibration into the profile, so when your printer cannot calibrate itself (-K) you click Apply Calibration after Build Profile and print with the calibrated profile. When your printer or RIP applies the calibration itself (-I), you do not, because the colour would be corrected twice. The Calibration & Profiling help, the windows after Create Calibration File and Build Profile, the -K and -I tooltips and the calibration card in Help now all say this.
- **"Randomise patch order" is greyed while Run type is Calibration** (forum report, ajaytanna). A calibration chart is always laid out in order, so each ink's ramp sits on its own strip, but the box still looked switched on and changeable. It and the seed controls (and the "Preserve Patch Order" row) are now greyed for a calibration chart, with the reason as their tooltip. Your setting is not changed: profiling charts keep randomising exactly as before.
- **"Was a strip read twice?" kept asking after you moved to the strip you had read** (#182, Knut 5969949735). With the reader on strip A, reading strip B filed B's colours as strip A, and the window rightly asked. If you then chose "Re-read strip A" but moved the reader to B and read B there, ChromIQ compared B with the reading still filed as A (which was B) and asked "Strip B looks very like strip A" again, on every re-read of B. A reading the window asked about, and you did not keep, is now set aside: it is never compared with again, and its strip counts as unread until you read it, so the chart is not called complete while strip A still holds strip B's colours (before, it could be saved that way, which is where the very high errors in that measurement report came from). The progress figure does not count it either, and when every other strip is read the reader goes back to it. If you stop before reading it, its readings are left out of the saved file, so the strip is still unread when you resume. The window also has a third answer, **I read strip B**: the reader goes to strip B to read it again there, and strip A waits to be read. Its wording is proposed and shows already.
- **A verification's progress bar fell to 0 % when the measurement was finished** (#182, Knut 5973177088). The bar counted the readings before they were moved into the verification's dated folder, so it found none and stayed at 0 %. It now counts them where they were filed, and shows 100 % for a complete verification. (During the measurement the bar counted correctly in every run we could make with the replay instrument, on Knut's own project, including his route Create Chart, Print, Measure; if it stays at 0 % while you read, please send the log.)
- **The hover card now says why a colour range has fewer spaced confirmations than yellow patches** (#182, Knut 5969949735, 5973177088). The counts were right by the approved rule (three confirmed patches at least ΔE 6 apart): on run 4, blue patches A6 and L1 are only ΔE 2.9 apart, so A6, E1 and L1 count as two; on the 1944-patch chart, the four magenta patches are the same corner colour (all within ΔE 4.7), so they count as one. A card whose range has not learned yet now lists the confirmed patches and, when some of them count as one, says "Patches closer than ΔE 6 in colour count as one confirmation, so the range needs more different colours." Every one of the 13 colour ranges is tested to register re-read confirmations and to learn at three spaced ones, both for RGB charts and for charts judged by their expected colours, and every card message is tested. The purple cards differ because some purple patches are confirmed by a re-read and others are judged like a confirmed one; both are correct. *(Changed in beta 9: Knut ruled that close patches counting as one was wrong, so the ΔE 6 spacing and these card lines are gone; see v4.3.3-beta.9.)*

## v4.3.3-beta.7

**Check & Refine always offers refinement and says which strips to re-measure first and why; ChromIQ notices a strip read twice; press K to calibrate again during a measurement; verification sheets are judged against what your profile predicts; and fixes for CMYK charts with a printer calibration, for strip and patch patterns, and for Run type Calibration.**

**For ajaytanna (CMYK, CR30 and PrintFab, printerknowledge.com):** thank you for the report and the screenshots. All three problems are fixed. Picking the CR30 preset now sets Device Type to what its patches really are (RGB), and if your CMYK calibration does not fit that, a window tells you how to get a CMYK chart ("Edit patch recipe", then Device Type CMYK). The profile build failed because ChromIQ's measuring engine wrote the printer calibration into the measurement as "nan" for every chart made with a calibration; that is fixed, and a measurement you already took is repaired automatically from its chart the next time you build (the original is kept in the "old" folder), so you do not need to measure the 450 patches again. And a CMYK measurement can now be imported into a CMYK run.

**For jctay (strip and patch patterns, printerknowledge.com):** thank you for finding this. The cause was in ChromIQ, not in your instrument or in ArgyllCMS: with strip pattern "0-9", ChromIQ printed labels like "10", "11" … that "0-9" cannot express. ChromIQ now follows ArgyllCMS's pattern rules exactly, and a pattern that cannot label your chart turns red before anything is built. The sheet you already printed can be read with ChromIQ's own measuring engine (Preferences ▸ Measurement, ChromIQ engine) without reprinting; ArgyllCMS's own chartread cannot read it, and ChromIQ now says so plainly instead of failing.

### New

- **Verifications from an earlier profile** (#182, Knut). When you choose Verification for a run whose profile was replaced after its verification measurements were made, or after its FROM PROFILE GAMUT chart was made, one window says so, with no sound. For old measurements and a FROM PROFILE GAMUT chart from the earlier profile, the default "Archive them and make a new chart from the current profile" moves the measurements and their reports to the "old" folder inside "verifications" and opens Create Chart on FROM PROFILE GAMUT with the run's last settings (the old chart moves when you press Generate Chart, as before, so the run is never left without a chart). For old measurements and an ordinary chart, "Archive them" moves them and opens Create Chart on that chart, so you can check it and go on to printing. When only the gamut chart is old, "Make a new chart from the current profile" opens Create Chart the same way. "Keep them" changes nothing and is asked again after ChromIQ is restarted. Quality_Check reports always stay. ChromIQ decides from the profile's own creation time, the date folders' names, the snapshot charts' creation times and each sheet's own print record, never from file times. The window waits while another window is open and never appears during Start or a measurement.
- **A verification sheet is checked against what your profile predicts (#182).** While a verification chart ChromIQ printed is measured, each patch is now compared with the run profile's prediction of the ink values that really went to the printer: the chart's own RGB for a raw print, the converted values for a print through the profile (any intent). The red outline then uses the limit for a chart made from a profile (ΔE 30 by default) and ignores the strip outlier setting, so a shifted or wrong strip is outlined even when the whole strip is off; the hover card says "Expected: profile prediction". The painting after a measurement uses the same values. On Knut's gamut sheet the pure-blue corner went from ΔE 105 to 2.2, and on a second printer's sheets the typical patch from about 28 to 4. ChromIQ keeps the old comparison (the sRGB estimate at ΔE 95) when it cannot know what was printed: a sheet printed outside ChromIQ, a run without a profile, a profile changed since the sheet was printed, a profile built under another light (an illuminant other than D50, another observer or FWA compensation), or a conversion that fails. chromiq.log says which was used and why. Approved by Knut (5964173774, 5964384250).
- **A CMYK or multi-ink measurement can be imported into a run whose chart has the same inks.** Measure → Import measurement (profiling and verification runs), Build Profile → Load measurement data and Check & Refine's import now take a CMYK (or CMY, or more inks) measurement of the run's chart. It is checked like an RGB one: the inks must be the chart's, more readings than the sheet carries is a different chart, fewer is a partial measurement, and every patch's device values must match the chart's patch with the same number. A CMYK measurement of another chart, an RGB measurement into a CMYK run and a CMYK measurement into an RGB run are refused with a reason that names both. i1Profiler `.mxf`/`.cxf` measurements of a CMYK chart convert too (they were RGB only). A calibration run still cannot import, as before.
- **"Was a strip read twice?"** (#182, ChromIQ's measuring engine, strip mode): each strip you read is compared with the strips already measured. When it looks very like one of them, ChromIQ asks, for example "Strip D looks very like strip C, which you already measured. Did you read strip C again?", with **Re-read strip D** and **Keep, it is strip D**. It compares only what you measured, never the chart's expected colours, and it asks only when the two readings match far more closely than the strip's own patches differ from each other, so strips of an ordered chart that merely look alike on matte paper do not set it off. Reading a strip again where the reader is never asks. The window plays the Instrument error sound. ArgyllCMS's own strip test stays off (-S) as before.
- **Calibrate during a measurement with K** (#182, ChromIQ's measuring engine, strip and patch by patch; Knut 5965478577, 5965735823, Basti 5965500670). Press K (k, K, or the K key on a Cyrillic layout) and the instrument takes a new calibration before the next strip or patch, without ending the measurement; afterwards the same strip or patch is offered again. Pressed during a swipe or while a question is open, it waits for the next strip or patch. Cancel calibration keeps measuring with the calibration you had. If a calibration fails, nothing more is read until one succeeds (an instrument can be left holding a bad reference after a failed calibration), and the window offers Try again or Save and stop. The placement window plays no sound. An optional **Calibrate** button can be switched on in Preferences ▸ Measurement (off by default); while a measurement runs it stands where the disabled Save as Defaults stands. K is on the keyboard help card, the printed card and every "Calibration complete" window. With ArgyllCMS chartread K does nothing (a log line says so; before, a typed k could start a strip read, or in patch-by-patch end the session without saving on a Cancel), and it is not available for the CR30 or whole-sheet readers.

### Changed

- **Rebuilding a profile moves only the profile** (#182, Knut 5964384250). "Build here anyway" no longer moves the run's dated verification measurements to "old"; they, their reports and the verification chart stay until you choose Verification and answer the window above. The rebuild warning is reworded: it no longer says each sheet "was printed through the profile", which is untrue for raw and FROM PROFILE GAMUT sheets.
- **Check & Refine: refinement is always offered** when at least one patch is above your limit (#182, Knut). The rule "more than three quarters of the strips, so start over", which told good 648-patch profiles to start over with no way to refine, is gone. Starting over is advised only when more than half of all patches are above your limit, and refinement stays available then too.
- **Check & Refine: two lists, worst first** (#182, Knut). "Re-measure these strips first" lists the strips with a patch that stands out clearly from the rest of the check (measured against that check's own spread, so it adapts to every printer) or that looks partly read as its neighbour, each with one sentence saying why; then the other strips above your limit, with their worst patch and how many patches are above. You choose "the strips listed first" (the default) or "all strips above your limit", and the guide goes through them in chart order.
- **One ΔE formula, named on every number** in the Check & Refine window and its report (ΔE00 by default), and no more strip averages. "Re-measuring the flagged strips can help" stays.
- **Patches a re-read already confirmed (yellow) are not offered again** by Check & Refine, and the window names them.
- **The saved Quality_Check report says what the window says**, the start-over note and the strip lists included.
- **Each ink's ramp starts its own strip on a calibration chart** (#182, approved by Knut). targen makes one paper white and then the ink ramps one after another, and they were laid out in that order, so a ramp ran on into the next strip: on a chart with 20 patches per strip the last magenta patch was the first yellow step, and the yellow strip ended on fill-up whites. Now every ramp starts a strip of its own with its own paper white; a ramp longer than a strip carries on to the next one, the next ramp still starts a fresh strip, and the rest of a ramp's last strip is paper white. printcal averages all the paper whites. With "Single Channel Steps" equal to the patches per strip (20 and 20, 27 and 27) the chart has exactly as many patches as before and no fill-up; with other strip lengths it can have a few more paper whites, and the estimate in Chart layout information counts them. For RGB, CMYK and any number of inks, with the ChromIQ layout engine and with printtarg. Only a calibration chart made by targen from "Single Channel Steps" alone is rearranged; profiling charts, loaded patch sets and a calibration chart with other patches added keep their order. Measured with ArgyllCMS (fakeread and printcal): the calibration is identical when the sheet has the same number of whites, and differs by at most 0.0008 when it has more, which is the extra whites' weight alone.
- **"Use as pre-conditioning profile" is described as what it does**: it spreads the new chart's patches evenly by how colours look on your printer and paper; it does not aim them at the colours that measured badly. The button keeps its violet colour, and the same correction is in the Profile Built window and the help of Create Chart's refinement profile.

### Fixed

- **Strip and patch patterns follow ArgyllCMS's rules, so every chart ChromIQ makes can be measured** (forum report; Knut, #182 5965589190). With the strip pattern "0-9" on a 14-strip chart, ChromIQ printed strips "10" to "14", which ArgyllCMS's pattern does not have, and both ArgyllCMS chartread and ChromIQ's engine stopped with "Bad location field value '(null)' on patch 266". ChromIQ now labels strips and patches exactly as ArgyllCMS's printtarg does, so letters or numbers can be used on either side (for example strips 1, 2, 3 with "0-9,@-9;1-99" and patches A, B, C with "A-Z"). A pattern that would make a chart the readers cannot read back (too few labels for the chart, or strip and patch labels that run together, such as numbers on both sides) turns its box red, the reason appears under the preview and Generate Chart stays unavailable until it is changed; nothing is built. The help beside both boxes now explains ArgyllCMS's rules with examples that work; the old help recommended "1-999" and "0-9", which ArgyllCMS reads as a single digit. Charts made with the default patterns are labelled exactly as before.
- **Sheets already printed with a pattern whose labels do not match** are read by ChromIQ's engine as printed, without changing the chart file. With ArgyllCMS chartread selected, the Measure tab says plainly that chartread cannot read such a sheet and starts nothing. A sheet no reader can measure is refused before anything starts. ChromIQ no longer switches to ArgyllCMS chartread after the engine stops on such a chart (it failed the same way), and the log names the real reason instead of "unknown error". Restore Used Chart redraws such a chart with the labels it was printed with.
- **Measuring no longer hangs at start on a Mac whose Bluetooth serial port does not answer.** Before it looks for an instrument, ArgyllCMS opens every serial port it can see, and on macOS 27 opening the Bluetooth port (`/dev/cu.Bluetooth-Incoming-Port`) could wait for ever, so the measuring engine, ArgyllCMS's own chartread and the other tools never started. ChromIQ now tells ArgyllCMS to skip that port for every tool it starts, whether "Faster instrument connection" is on or off. A value you set yourself in `ARGYLL_EXCLUDE_SERIAL_SCAN` is kept, and USB serial instruments are never skipped. Skipping the port only stops the search; with no instrument plugged in, that port is number 1 in ArgyllCMS's list and the measurement would still open it. So before Start Measurement or Read Single Patches starts a reader, ChromIQ now works out which port it would use, without opening anything, and when that port is the Bluetooth port it starts nothing and shows the "No Instrument Found" window at once. USB instruments, USB serial instruments and a SwatchMate Cube's own Bluetooth port are used as before.
- **A chart printed with a printer calibration can be profiled again after ChromIQ's measuring engine reads it.** For any chart made with a calibration (applied with `-K` or included with `-I`; RGB, CMY, CMYK or more inks; any instrument including the CR30), the engine wrote the calibration into the measurement as `nan` instead of numbers. For RGB, CMY and CMYK the profile build then failed with "Field 'CMYK_C' has unexpected type" (or 'RGB_R'); with more than four inks ArgyllCMS read the damaged calibration as zero for every ink, without an error. The cause was one line in the ArgyllCMS library code the engine is built from, on a path only ChromIQ uses; it is fixed, and the measurement now carries the same calibration as the chart. Measurements already written that way are repaired, see the next entry. Printing a verification chart through the profile of such a run now takes the calibration from the chart instead of the damaged measurement, and says so in the log.
- **Measurements with a damaged copy of the printer calibration are repaired, and build.** Before ChromIQ runs an ArgyllCMS tool on a measurement (Build Profile with colprof or the ChromIQ engine, Check & Refine and the other profile checks, averaging and merging reads, colverify, printcal, and resuming a measurement), it now checks the measurement's copy of the printer calibration against the chart. When the copy differs from the chart's and cannot be a real calibration (the `nan` above, or numbers outside 0 to 1, flat or not rising steadily), and the chart is provably the one that was measured (same calibration table shape, same device values for every patch), the copy is replaced with the chart's. A copy that is a real calibration but differs from the chart's, for example a measurement printed with another calibration, is never changed; ChromIQ only notes it in the log. Only that table changes: the readings and the file's date stay as they were, the file as it was is kept in the run's `old/<date-time>/` (a verification's in its date's `old/`), and patches confirmed by a re-read stay confirmed. ChromIQ says so once, in a window, and never while a measurement is running or over another window: a repair made when a measurement is resumed is shown once that measurement has ended. When no such chart can be found, the build-failed window now says that ChromIQ wrote the damaged table, instead of asking whether the file was edited by hand.
- **"Device Type" now shows what a preset's or loaded patch set really is** (forum report: CMYK, CR30). Picking a built-in preset (CR30, ColorMunki, i1Pro, Pharmacist, Knut, Scanner, Red River; every one is print RGB) left whatever Device Type was on the panel, so after choosing CMYK and then a preset the panel said CMYK beside RGB patches, Generate laid out the RGB patch set, and a CMYK calibration refused it with "set Device Type to CMYK" although it already said CMYK. Every preset, a loaded or attached patch set, a patch set applied from the editor and a run's own patch set when you select the run again now set Device Type from the patch set itself, and clear the add/remove-colorant rows. A patch set whose colours no Device Type makes is left as it is.
- **A preset's patch set that does not fit the printer calibration is refused before anything is built**, with a window that says how to get a chart for the calibration's inks: tick "Edit patch recipe (override preset)", set Device Type and press Generate Chart (or set the calibration to "None"). The preset stays selected, so that box is there to tick.
- **CMYK and multi-ink measurements in views that read RGB only.** The Measurement Report, its patch check, the automatic report after a measurement and the measurement details window said "No device RGB columns" or nothing at all for a CMYK measurement; they now say "This view supports RGB charts only for now" and that nothing is wrong with the measurement.
- **Replacing a measured printer calibration names the runs built on it again.** The question before a new calibration chart replaces a measured one is meant to list the profile runs built with that calibration. It read the runs' records the wrong way and always found none, so the list never appeared.
- **The Measure tab's pre-flight and "This chart already has a measurement" no longer open on top of another window.** They wait until it closes and then ask.
- **"Replace the stored chart" keeps the chart it replaces.** Measuring a different chart into a verification date that already had one copied the new chart over the old one in `<date>/chart/` and kept nothing, and left the old chart's extra files mixed in (a gamut chart's `-verify-reference.ti3` beside a regular chart made Restore Used Chart bring back a reference, so Print forced Raw). The old chart now goes to `<date>/old/<date-time>/chart/`, in the same folder as the date's old measurement once the new one is saved, and the new chart is stored on its own. If nothing is saved (Cancel on a later question, no instrument, a measurement that read nothing, an import the date refuses), the old chart is put back, because the date still holds the measurement made with it.
- **Charts record their creation date in English, as ArgyllCMS does.** Under another language the `CREATED` line of a gamut chart (and of charts laid out by ChromIQ, relaid charts, i1Profiler imports and exports, and colverify reference files) used that language's day and month names, for example "Fr. Okt. 02". Charts already written that way are still read correctly in every language ChromIQ ships.
- **Demo projects: verification dates come after the profile they verify.** They are history (Demo-Verify-History spans a year, so its trend graph reads as a drifting printer), but the generator builds the profile now, so every date was older than its profile. The demo profile is now dated back to before its first verification (ICC header date and file time); the dates stay where they were.
- **Check & Refine no longer loses a patch when a line of profcheck's output arrives in two pieces** (#182; Knut's run2 lost patch B26 that way).
- **Check & Refine in Manual mode uses the Manual panel's own limit**; it used the Guided panel's.
- **Run type Calibration no longer builds into a profile run** (#182, Knut). With a run whose chart came from a preset or a loaded patch set, Generate Chart in Calibration rebuilt that run's chart and moved its measurement and profile into the run's `old/` folder, without a window. In Calibration, Generate Chart now always makes the calibration chart with targen into the project's `cal` folder. Picking a built-in preset, "Load patch set" and applying a patch set from the editor say that they are not available for a calibration chart and change nothing, and the live preview does not re-lay a chart out while Calibration is selected.
- **A preset or patch set no longer follows you to another target** (#182, Knut). Switching to or from Calibration, to another run type or to another project drops it, and the "Edit patch recipe" and "Edit page layout" boxes start unticked on every target. Back on a run whose chart came from a patch set, that patch set is attached again and locked. A run whose chart was made by targen no longer keeps the previous run's patch set. A chart built from a preset or a loaded patch set into a New run or a new project keeps its patch set, and typing in the project name box changes nothing.
- **A calibration chart is printed in order** (#182): with the ChromIQ layout engine its ramps were shuffled over the sheet although "do not randomise" was on; they now run strip by strip in order. A CMYK calibration chart was also marked as shuffled (`RANDOM_START`) after it was built, because its four ramps are easy to tell apart; a calibration chart now keeps its in-order mark.
- **A calibration chart made with printtarg is printed in order too** (#182). With "Use the ChromIQ layout engine" unticked, Run type Calibration took "Randomise" from the layout settings and unticked "Preserve patch order", so printtarg shuffled the calibration chart, and its ink ramps could not be given a strip each. In Calibration printtarg now always keeps the patch order, and the ramps start their own strips as they do with the layout engine. Profiling charts still follow "Randomise" and "Preserve patch order".
- **The "Calibrate my printer" help card** says how the calibration chart is made (by targen, from "Single Channel Steps", so the Patch Set Editor is not needed) and that Generate Chart there writes only into the project's "cal" folder.
- **The log no longer calls a Generate on a loaded patch set a "live preview"**.


## v4.3.3-beta.6

**Continue to next or jump to unread; yellow outlines learned per colour range; progress that counts each patch once; and a Check & Refine window that shows every line.**

### New

- **Continue to next or jump to unread** (#182, ChromIQ's measuring engine): when you read a strip or patch again while others are still unread, ChromIQ asks once per measurement whether the reader should go on to the next one or jump to the closest unread one, and keeps your answer until the measurement ends. The window plays the Instrument error sound to get your attention. Your own moves (f, b, n, a click on the preview) always win, and a chart with nothing unread behaves as before.

### Changed

- **A red patch turns yellow by itself only from confirmed patches of its own colour range** (#182). There are 13 ranges: greys (dark, mid, light) and ten hue ranges from pink/rose to magenta. On an RGB chart, including one made from a profile, a patch's range comes from the chart's RGB numbers for it, read as sRGB (as ArgyllCMS targen estimates them without a profile), so the ranges mean the same on every printer; blue reaches to hue 315°, so the most saturated blues are not split between blue and purple. On other charts (CMYK, grey, more channels) the range comes from the patch's expected colour against the chart's own white. A range learns once three of its patches, at least ΔE 6 apart, were each read again and gave the same colour; then its other red patches that are off the same way turn yellow, earlier ones included, and they turn red again if the range loses a confirmation. A patch you confirmed stays yellow either way. The hover card shows the patch's range, and on a red patch how many of the three it has.

### Fixed

- **Re-reading patches no longer raises the measurement progress** (#182). A resumed measurement counted a re-read patch a second time, so the header could show 100 % while patches were still unread; progress now counts each patch of the chart once.
- **Check & Refine: the start-over verdict is translated and reaches the saved report** (#182). The reason sentence is translated, and the saved Quality_Check report now carries the start-over verdict and its reason, the worst patches, and translated headings, as the window does. The grade text keeps "Re-measuring the flagged strips can help" (Knut).
- **The Check & Refine result window shows every line** (#182): the strip and patch lists are no longer cut off after two lines, the flagged strips wrap into rows instead of running off the right edge, the last sentence is no longer clipped, and in German the buttons no longer overlap when the window is made narrow. This was already so in earlier versions.
- **Guided refinement says the order it really uses**: the strips are visited in chart order, not "worst ΔE first" (#182).
- **The log tells the truth about resuming a dated verification** (#182): it no longer says there is nothing to resume from just before the verification is resumed.
- **A profile build is now in the log** (#182): the ChromIQ engine writes every build setting and the result (fit, grid sizes, time taken), and a colprof build says how it ended.

## v4.3.3-beta.5

**Two flag limits and a yellow outline for patches confirmed by a re-read; outlines that stay after the measurement; and printer calibration with Apply & Embed (-K) done the way ArgyllCMS does it.**

### New

- **Two limits for flagging a patch**, in Preferences ▸ Measurement: one for charts whose expected colours are estimated (default ΔE 95, the limit ArgyllCMS's own chartread uses) and one for charts made from a profile (default ΔE 30). The chart decides which applies. A limit you had changed yourself is kept (#182).
- **Yellow outline:** a red patch that you read again and that gives the same colour is outlined in yellow: a real difference your printer and paper cannot reach, not a misread. Later patches of a similar colour with the same kind of difference turn yellow by themselves. The hover card says which (#182).
- **The confirmed patches are remembered** with the measurement and come back when you continue or refine it (#182).

### Changed

- **Restore Used Chart keeps the chart it replaces** in the run's `old/` folder (page images apart, which are made again when needed); before, it was discarded. The run's `.cht` is no longer stored with the chart, is kept on restore when it matches the restored chart and otherwise moves to `old/` together with its `.cie`. The window says what happens (#182).
- **A calibration must be for the chart's inks** for both Apply & Embed (-K) and Embed (-I), as in printtarg; a mismatch now opens a window that says how to fix it (for example, set Device Type to CMYK) instead of a line in the log (#182).
- The hover card leaves a blank line between its sentences (#182).

### Fixed

- **Apply & Embed (-K) with ChromIQ's layout engine applied the calibration twice.** The engine wrote the calibrated values into the chart file as well as onto the printed page; the profile then described the printer without the calibration, and Apply Calibration added it a second time (about ΔE 21–27 off in a model printer). The chart file now keeps the uncalibrated values, as printtarg does. A run made with an earlier version is detected, and Apply Calibration and Check & Refine warn before using it (#182).
- **Verification printing of a run printed with -K** now goes through the profile and the run's own calibration (in a model printer from ΔE 33 to 1.5). A verification chart that was itself made with -K is not printed through the profile, and printing raw without the calibration asks first. Every chart now records how its calibration was used (#182).
- **The red and yellow outlines no longer disappear when a measurement ends.** The redrawn preview used a different colour-difference formula (ΔE2000) than the live one (ΔE*ab), so a patch at 103 became 16 (#182).
- **Restore Used Chart never loses a file** when something fails halfway, and on a calibration the replaced chart goes into `cal/old/<date>/chart/`.

## v4.3.3-beta.4

**A fix for a crash when building a profile with ChromIQ's own profile engine on Apple Silicon.**

### Fixed

- **Build Profile no longer crashes** with ChromIQ's own profile engine when the perceptual and saturation tables are built from a gamut source (#182). Since beta 1 the Apple Silicon download uses a maths library (OpenBLAS) that needs more working memory on a background thread than macOS gives one by default; every background thread now gets enough.
- **"Stored chart differs" no longer appears for a chart that did not change** (#182). With "Save scanner files" on, every quality check rewrites the measured values inside the chart's `.cht`, and the comparison counted them as a change to the chart. The comparison, the Restore Used Chart button and the verification check now ignore those measured values; patch positions still count.
- **After reading a strip of a chart that was already complete, the reader moves on to the next strip** (#182), and the arrows above and below the preview follow. It stayed on the strip just read, the way ArgyllCMS's chartread does. A question window that asks to read the strip again still keeps it there.
- **A red outline on a patch is called "a large difference"**: either a misread, or a colour your printer and paper cannot reach. If reading the strip again gives the same value, it is real and belongs in the profile. Both help texts in Live preview explain this (#182).

## v4.3.3-beta.3

**Everything Knut found in beta 2: dated verifications offer their own measurement again, a saved report keeps the numbers it was saved with, and the measuring windows explain the beep and the red outlines.**

### Changed

- **A saved Measurement Report shows its "covers n of the total measurements" sentence as it was saved** (Knut, #182). Deleting or duplicating runs no longer changes it; pressing Update counts again. A report saved by an earlier version keeps counting live until it is updated once.
- **"Where are my files?"** names the files that Inspect a measurement and Inspect a profile save, and where they go, and says that outside a ChromIQ project Check & Refine and the two Verify tools save beside the measurement.

### Fixed

- **Choosing a dated verification that has a measurement** shows "Refine / resume" and "Show overlay" again, and refining it works: the new readings go back into that date. Switching Run type to Profiling no longer shows "The chart has not been measured yet" about the verification you just left (#182).
- **"Measure anyway" on a measured dated verification keeps the earlier measurement** in that date's `old/` folder, as the window promises. It was overwritten.
- **Verify against reference no longer leaves a reference file beside a run's measurement.** That file has the name ChromIQ reads as the chart's own colour reference, so the run's Measurement Report then judged against the typed-in values.
- **Start sliding at the beep, said everywhere it matters** (#202): the Calibration Complete window for the i1Pro family and the ColorMunki, Preferences ▸ Measurement (which now names every strip reader), and the measuring steps of the Welcome cards and the Getting Started tour. Every strip reader is timed from its beep.
- **Strip Read Quickly** names the same strip time as the line under the preview: 27 patches at 120 ms read "3.3 s" in both (#202).
- **A patch outlined in red says why** on the hover card, with its ΔE*ab beside your limit from Preferences ▸ Measurement, and the help for "Show patch values on hover" explains the outline (#202).
- **Report Results**: each date heading sits centred over its PASS, FAIL or INFO (#182).
- Ukrainian file paths keep the real folder name `reports/`.

## v4.3.3-beta.2

**A chart built twice from the same seed now comes out the same on a Mac, and a handful of smaller fixes from the review of beta 1.**

### Fixed

- **The same chart every time on macOS.** ArgyllCMS's printtarg reads a value it never sets when it lays out patches for a strip-reading instrument (ColorMunki, i1Pro and others), so two builds with the same seed could place the patches differently, depending on what happened to be in memory. On a Mac, ChromIQ now starts printtarg so that this memory is always empty, which gives Argyll's intended layout every time: in Create Chart, in the presets window and in the demo projects. Windows and Linux are unchanged.
- **Inspect a measurement and Inspect a profile** never offer a folder you cannot save into, such as a profile inside a printer driver or a project on a read-only disk: the save window opens in your ChromIQ folder instead. Their button now reads "Save inspection…".
- **The Verify tools** say "Report saved beside your measurement" for a measurement outside a ChromIQ project, where the report really goes, instead of naming a reports folder.
- **A question closed without an answer never prints or builds.** "Stuck Print Jobs Detected" and the two "Scan doesn't match the chart" questions took a window closed without a click as "go ahead". Your Escape key was always safe; now every other way a window can close is too.
- **Preferences ▸ Measurement** no longer changes the stored values of the locked SpectroScan and CR30 rows when you click OK.
- **A long message from the ChromIQ chart-reading engine** that arrived in two pieces was lost; it is now put back together.
- Clearer German in Preferences ▸ Measurement and for "Untersuchung der Messung".

## v4.3.3-beta.1

**The i1Pro 2, 3 and 3 Plus are judged by their own reading speed, timed from the beep; reports and inspections are saved where they belong; and ChromIQ runs again on older Macs.**

### New

- **A new i1Pro preset: "A4-324p-1page-Portrait-w15.0mm-Uniform 6x6x6-Full Page"**, made by Knut: the same 324 patches spread over the whole A4 page, so a small i1Pro chart can answer every row of "Which presets can be used for verification?". ChromIQ now has 189 built-in chart presets.

### Changed

- **Seven of Knut's presets use the near-neutral offset he set for them**: i1Pro A4-572p and Letter-572p (Uniform 7x7x7-Edge Emphasis), i1Pro Letter-162p, and i1Pro 3 Plus A4-462p, Letter-429p and A3-336p now have the offset 7 he chose for one ring of near-neutral greys, so their patch sets change; the i1Pro Letter-648p preset now opens its own design in the patch-set editor. A chart you already made from one of them keeps its patches.
- Two i1Pro presets have new names: "A4-162p-1page-Portrait-w7.5mm-Uniform 5x5x5-Quarter Page" and "A4-324p-1page-Portrait-w7.5mm-Uniform 6x6x6-Half Page". Whether you chose to show or hide them is kept.

### Fixed

- **Reading speed for the i1Pro 2, i1Pro 3 and i1Pro 3 Plus** (#202). These instruments were judged with the first-generation i1Pro's limit, so an i1Pro 2 was told to slow down to 240 ms per patch when 120 ms is enough. ChromIQ now recognises the name each instrument reports and uses its own row in Preferences ▸ Measurement. An i1Pro 3 Plus is also recognised as a Plus when the ChromIQ chart-reading engine is used.
- **A strip is timed from the beep** (#202), the moment the instrument starts reading, instead of from the button press: the lamp's warm-up of about 0.7 s before the beep no longer counts against your reading speed. The beep itself is unchanged. Preferences ▸ Measurement explains this, and the SpectroScan and CR30 rows there are locked, because these instruments do not read strips.
- **The speed hint never contradicts itself.** It could say "Too fast · 165 ms per patch ... Aim for 165 ms or more"; the numbers are now rounded so they always sit on the right side of the limit.
- **A verification measurement writes its automatic report** into its dated `reports` folder, as a profiling measurement already did, when "Save measurement report" is ticked. The Measurement Report window then opens on that saved report.
- **Generate report always asks** whether to update the report you selected or create a new one, also in the cases where it could write without asking.
- **"Save report as PDF…" is greyed** while the report area shows no report.
- **Duplicating a run** gives the new run its own copies of the run's reports. The copies used to point at the run they came from, so the new run listed them under "Reports including multiple runs".
- **Inspect a measurement and Inspect a profile** save as "Measurement inspection - <name> - <date and time>.txt" and "Profile inspection - …", named like the Measurement Report's files, into the `reports` folder of the run, dated verification, calibration or project the file belongs to. A file of the same name is kept in `reports/old/`, never overwritten. A file outside any ChromIQ project is saved directly beside it, and nothing else is created there. Check & Refine and the two Verify tools follow the same rule. A failed save no longer replaces the inspection with "Could not read this measurement".
- **The colour swatches in reports** have equal grey bars on both sides and the colour is twice as wide, so asked-for and measured colours are easier to compare, on screen and in the PDF.
- **Older Macs.** ChromIQ declares macOS 13 as its minimum, but 17 of its built-in programs needed macOS 14, among them the chart-reading engine. Every part now runs on macOS 13. Intel Macs from before 2010 (for example a 2009 Mac running Ventura through OpenCore Legacy Patcher) can run the universal and Intel downloads again: they keep numpy below version 2.4, which needs a newer processor. Thanks to RobFor for finding the cause (discussion #201).
- **A precaution for macOS 27.** On a Mac set to German, macOS 27.0 can close a program the moment it shows a system message window (an Apple bug). ChromIQ was not affected in testing, and now sets its number format so that it cannot be.

## v4.3.2

**A small fix release: two texts now say exactly what they should.**

### Fixed

- The "Chart layout" line printed down the right edge of a sheet names a built-in preset exactly as it is written in the preset list, with the instrument in front. It used to move the patch width and the name's tail to the end.
- The help for "Load setup from preset" in the New Patch Set window no longer says the "by Pharmacist" charts are missing from the list, or that the list stays empty until you save a preset. It now says that the built-in presets with a setup are listed, marked ★, and that a preset with a layout but no editor setup is not.
- In Create Chart ▸ Manual with printtarg, "Print info in left clip area" sits directly under "Stamp settings down the right edge".

## v4.3.1

**Five new "by Pharmacist" chart presets, made by Pharmacist and quality checked by Knut, take the place of the last four that came only as page images.**

### New

- Five "by Pharmacist" presets with a full page layout: the ColorMunki Ergonomical target on A3+ landscape (924 patches, 1 page), on A3 landscape (725 patches, 1 page) and on A4 portrait (624 patches, 2 pages), and the i1Pro Real World Target in standard quality on 4x6" photo paper (600 patches, 4 pages) and on 5x7" photo paper (702 patches, 3 pages). Thanks to Pharmacist for the charts and to Knut for checking them.
- Each of the five is a "Full layout setup": it builds with the ChromIQ layout engine, can be laid out again on another sheet, and brings its design for the patch-set editor. All five are shown in the preset lists straight away.

### Changed

- The last four "by Pharmacist" presets that came as pre-rendered page images are removed: the i1Pro 10x15cm 600 and 13x18cm 648 photo cards, the ColorMunki A3 924 TC9.24 and the ColorMunki A4 702 ABW-optimized. A project you already made from one of them keeps its chart and opens as before. ChromIQ now has 188 built-in chart presets.

## v4.3.0

**The Measurement Report grows up.** ChromIQ 4.3.0 turns the report into six report types judged against named limit sets, including the published ISO 12647-7 and ISO 12647-8 values, adds evenness across the sheet and repeatability, and keeps every report as a dated document you can reopen exactly as it was saved. Create Chart gets a curated list of 187 ready-made presets, a finer layout engine and clearer sheet text, and ChromIQ is now complete in 14 languages.

### New

- **Six report types.** A pulldown above "Judged against" chooses what the report is for: **Full colour check** (everything ChromIQ measures), **Colour summary (one page)** to hand over with a job, **Grey and tone check** for the neutral axis and the mid-tone ramps, **Printing record (not graded)** that records what was printed and measured without judging it, and **Validation print check (ISO 12647-8)** and **Contract proof check (ISO 12647-7)**, judged against that standard's limits.
- **Limit sets.** A limit set is one column of numbers a report is judged against. ChromIQ ships **ChromIQ default**, **ChromIQ tight** and **Quick check**, two **Custom ISO** sets that start from limits researched from industry practice and are yours to change, and the published **ISO 12647-7:2016** and **ISO 12647-8:2021** values as read-only columns. The **Report limits** window (Preferences ▸ Reports) shows them side by side, and every row has an info icon that explains the metric and what you can do about it.
- **The report owns its limit set.** Each report is judged against the set chosen for it, and a report names its type and its limit set at the top. A metric whose limit is "–" is left out of the report entirely, graphs included.
- **Evenness across the sheet.** Two rows judge how even a print is over the page: the largest difference between two of the nine sheet areas, and the largest difference between one area and the whole sheet. The average share of the measurement noise is taken out before the result is compared with the limit, and a row is judged only where the chart has enough patches in each ninth of the page.
- **Repeatability.** Two rows of ChromIQ's own: how far apart repeated patches on one sheet read, and how far apart the same chart reads when it is measured again.
- **Paper and solids against the profile.** On a verification, the paper white and the solid colours are compared with the profile the sheet was printed through, and paper white is the patch printed with no ink.
- **ISO 12647-7 and ISO 12647-8 values ship**, values only, together with eleven bundled Fogra printing conditions, each with its credit. You can give ChromIQ a newer Fogra file yourself; the Reference values window says which copy is in force, set by set. Preferences ▸ Licences names everything ChromIQ ships that somebody else made.
- **A trend graph for every judged group**, titled "Trend over time", with a line for every limit and a description beside each label. A date that was not judged is marked with a red x.
- **Reports across runs and projects.** A report can cover several profile runs or several projects, and projects kept in different folders can share one. Calibration runs make reports too.
- **Saved reports are documents.** "Report shown" lists every saved report, grouped by project and run, and "New report…" starts a fresh one. A saved report opens, and prints to PDF, exactly as it was saved. Nothing on the page changes until you press **Generate report**, which then asks whether to update the report you selected or create a new one; either way the result is worked out by this version.
- **"Before you measure this verification chart"** tells you on the Measure tab which metrics the chart you printed can answer, and **"Which presets can be used for verification?"** does the same for every preset before you print. Presets made for verification are marked ●.
- **A curated preset list.** The gear in Create Chart ▸ Manual ▸ Presets opens **Settings for built-in presets**: tick the presets you want to see directly, and the rest wait under "▸ N more presets". The list can be exported and imported as a file, and can be filtered by the paper chosen in Create Chart (off by default).
- **New built-in presets from Knut**, among them seventeen charts for the two photo-card sheets, eight 7.5 mm i1Pro "Maximised - No Clip-border" charts, six straight-strip CR30 charts, and nine "by Pharmacist" charts with a full page layout.
- **i1Profiler measurements for profiling runs.** A profiling run can import an i1Profiler measurement on the Measure tab, as a verification already could.
- **"Save measurement report"** is on the Measure tab, and **Preferences ▸ Reports** holds the Measurement Report's defaults.
- **Text on all four edges of the sheet**, with an Alignment box for the line along the bottom, font sizes in half points, and the ChromIQ branding placed at the end of the clip border.
- **Help windows show their headings and lead-ins in bold**, in every language.
- **Ukrainian**, contributed by LackiUA on issue #198, makes ChromIQ fourteen languages.
- **A demo package**, `ChromIQ-Demo-Projects_v4.3.0.zip`, is attached to the release: projects that show every report type, every limit set and every metric, to try without an instrument.

### Changed

- **Every row reads PASS or FAIL**, a row the chart cannot answer reads N-A with a note saying what the measured chart lacks, and a sheet the report does not judge reads INFO. A metric that does not apply never counts against your result. The two Pass-threshold boxes of earlier versions are gone.
- **A profiling measurement is no longer graded**: its own chart built its profile, so the report records it instead.
- **One name per metric everywhere**, the same in the report, its graphs and the Report limits window, with the unit.
- **Report text is written for the person the report is handed to.** It speaks about the measured chart, not about ChromIQ's windows.
- **Where a report lives.** A report of one measurement stays in that date's folder, a report of several dates of one run with that run, a report across runs with its project, and a report across projects in the ChromIQ folder. Reports already on disk stay where they are.
- **The layout engine's two modes are cleaner.** In "Prioritise chart area, then fit patches to it" the columns and rows, the minimum patch width and the margins decide the chart; a patch size, patch scale or chart offset typed for "Prioritise patch size" no longer takes over.
- **With the CR30**, "Use the ChromIQ layout engine instead of printtarg" is ticked and locked, because the CR30 is always laid out by the engine.
- **Most i1Pro and i1Pro 3 Plus built-in presets have new names** that also say what their patch set holds, for example "A4-324p-1page-Portrait-w7.5mm-Uniform 6x6x6". Your ticks in "Settings for built-in presets" stay as they were.
- **Save as Defaults** brings a session back as it was saved, for every instrument and paper.
- **A found calibration file** is offered where the layout that is in use reads it: in the layout section's "Printer calibration" with the ChromIQ layout engine, in printtarg's own fields otherwise.
- **The main button of a window** is filled in that window's colour, and a destructive action is never the default. Selected rows take the colour of their tab.
- **The paper lists** name the orientation in your language.
- **No text says "drift"**; ChromIQ says "change".

### Fixed

- **Build Profile no longer empties the profile it replaces.** A second build on a run that already had a profile left a zero-byte file and no copy; the previous profile is now kept in the run's "old" folder.
- **A report could be judged against several sets of limits at once**, could drop measurements without saying so, or store measurements you had not ticked. A report now holds exactly the measurements and the one limit set it was made with.
- **Save report as PDF writes the page on screen**, also after a setting was changed and not yet generated.
- **Renaming a project or deleting a profile run keeps saved reports right.**
- **Keys pressed at a ChromIQ window no longer reach the instrument**, and closing "Wrong Strip Read" with the window's own close button no longer accepts the misread strip: it asks for the strip again.
- **A reopened project builds the chart it was built as**: the automatic patch count, the paper, a built-in preset's patch set and a patch set loaded from a file.
- **Margin readings and warnings describe the sheet you are looking at**: the Margin Inspector, the bottom-text and strip-letter warnings, and the remedies they name, which now point at a control that helps.
- **Honeycomb charts** keep their strip letters, outlines and blanking right with "Show only measured patches".
- **Selecting a scanner preset** no longer takes seconds, **FROM PROFILE GAMUT** no longer freezes the window, and switching Run type to Verification no longer stalls it.
- **"New Patch Set…" opens with the design of the preset chosen in Create Chart**, on that preset's own paper, not with the design of the last chart built.
- **An own preset renamed or copied outside ChromIQ keeps its patch set**, and a copy no longer disappears the next time you save.
- **Saving a preset no longer deletes another one** whose file name differs from its preset name only in upper and lower case, or in how an accented letter is stored.
- **Apply Calibration finds the project's calibration.**
- **A rare crash** when memory was cleaned up while a window was still receiving an event.
- **Translations**: every text is in all fourteen languages, each translation read a second time against the English, and labels that were cut off, or ran into each other, in some languages now fit.

### Known issues

- **Do not open a 4.3.0 project in ChromIQ 4.2.7.** 4.2.7 cannot tell that the project is newer, and saving it there drops the report settings this version keeps for its runs. If it has happened, set the run's "Default for this run" again in Edit limits.

## v4.2.7

**The output pane stops dragging you back to the bottom.** One fix, reported by
a user who was trying to read what had already scrolled past while a profile was
still building.

### Fixed

- **A log pane follows the tail only while you are already at the bottom.** Scroll
  up to read something and the next line of output no longer throws you back
  down; scroll to the bottom again and it resumes following. Nine panes across
  the app had the old behaviour, not one: Create Chart, Measure, Build Profile,
  Check and Refine, the spot-read window and the tool windows.

  Two further doors into the same panes needed their own fixes. The Create Chart
  tab collapses the patch-arranging output into one live percentage line and
  rewrites that line in place rather than appending, so it asked the "are you at
  the bottom?" question using the answer left by the last appended line: a reader
  who scrolled up after the percentage started ticking was thrown back down on
  every tick. And the line naming your instrument is replaced by removing it and
  adding the new one, so the question was asked of a log one line shorter than
  the one you were reading. A reader one line from the bottom was pulled down,
  and a reader at the bottom was thrown to the very top of the log. That last one
  has been there as long as the line has, on Build Profile and on Check and
  Refine, and nobody had reported it.

## v4.2.6

**A profile built from an i1Profiler measurement could record its paper white as
almost black, and nothing said so.** That fault has been on the stable line for
as long as the import has existed, and it is what this release is for. The rest
of it is the same road in: a complete measurement turned away as partial, a
measurement already sitting in a run that carried the fault in silence, an
export ChromIQ refused to read at all, and a chart in the project you have open
offered to you as another project's.

### Fixed

- **A profile built from an i1Profiler export recorded its paper white at
  lightness 8 instead of 95.** An i1Profiler CGATS export can write its XYZ
  columns on the 0 to 1 reflectance scale. ArgyllCMS's converter scales the
  device columns and the spectral columns and passes the colour columns
  straight through, so the converted measurement reached the profile builder a
  hundredfold too small. Relative colorimetric normalises the paper white away,
  so the profiles looked ordinary, while absolute colorimetric, paper
  simulation and every figure in the Measurement Report were wrong and nothing
  reported it. The scale is corrected on the way in now, using ArgyllCMS's own
  `spec2cie` rather than ChromIQ's arithmetic, so the numbers the profile
  builder is handed are the numbers it would have worked out for itself.

  **It decides by asking the file, not by the size of the numbers.** A chart
  made only of very dark patches has genuinely small colour numbers, and
  ChromIQ can generate exactly such a set, so a rule that rescaled anything
  small would destroy a correct measurement. The patch printed with no ink is
  the bare paper, and no printable medium is black: a file whose no ink patch is
  also its lightest and still reads almost black is on the wrong scale and can
  be nothing else. Where a file has no bare paper patch, the measured spectra
  are asked instead, and only when they can be trusted. A file that offers
  neither is left exactly as it is and nothing is said, because guessing can
  ruin a good measurement and saying nothing cannot. Every measurement file in
  the project, 426 of them, is byte for byte unchanged by this.

  **If you have a profile built from such a file, build it again, and import
  the measurement again first.** The correction happens on the way in, so
  re-importing the i1Profiler export is what produces a measurement with its
  colours on the right scale. Building again from the file already in the run
  folder would reproduce the fault exactly.

- **A measurement already in a run now says when its colours are on the wrong
  scale.** A file converted by an earlier version still carries the fault, and
  Build Profile used to arm its button and say nothing. The measurement line
  names it, and the Build button's tooltip explains what to do about it. Your
  file is not touched and the build is not forbidden: what it owes you is that
  it is not silent.

- **A complete measurement of a ChromIQ chart was refused as partial.** A
  printed sheet is filled to the end of its last strip, so a 400 colour chart
  is laid out as 414 patches. Two places counted those fill up rows as colours
  you were meant to measure. The Measure tab refused a complete import outright
  ("Nothing has been imported, measure again") and the Build Profile import
  filed it with "part of the chart was not measured". Both go through one
  counting rule now, and it knows the fill up rows of both layout engines.

- **An i1Profiler export of device values and spectral readings is read.** Such
  a file converts cleanly and comes out with no separate colour columns.
  ArgyllCMS builds a profile from it without complaint; ChromIQ asked for a
  colour column that was never going to be there and turned the file away.

- **A chart in the project you have open was announced as another project's.**
  The check compared the open project's folder as configured against the
  chart's folder as resolved, so the moment your ChromIQ folder was reached
  through a symlink the two spellings of one folder disagreed and the run's own
  chart was offered as a stranger's. No chart was ever lost to it; the question
  you were asked was the wrong one.

## v4.2.5

**Five things an audit of the beta-4 plan found on the stable line.** None of
them is report work; that is on the beta.

### Fixed

- **The Guided sheet takes its text-edge distance from Preferences, not from a
  number in the code.** Knut asked that the identification text stay within the
  default "Text distance from edge" setting in Preferences → Chart Layout, and
  not a hardwired margin. Guided mode and a printtarg chart carry no layout
  recipe, so three places read the built-in default directly. They ask for the
  preference now and fall back to the same number, so nothing moves today and a
  stored preference reaches every path the moment one exists.

- **A helper nobody called is gone.** Three more like it are recorded rather
  than removed, because one of them may be a dropped branch rather than dead
  code, and that is not a sweep's decision.

### Also

- The chart note is now checked at 150 dpi as well, the one resolution a report
  said it was dropped at. It is not dropped there, and has not been since the
  "the text is never dropped" ruling; the gap was in the test, not the sheet.

- The seed tick is checked where it is stored. Six tests covered the panel
  while the claim was about the run's own record on disk.

- Two design documents stopped asking a question that was answered on
  4 September: whether ChromIQ's measuring step accepts a CMYK chart. It does.
  The wall is at reporting, not at measuring.

## v4.2.4

### New

- **Auto align works on hexagonal charts.** Pressed on a honeycomb it used to
  decline and move nothing, while the same button placed a rectangular chart of
  the same 648 colours to within 0.6 px. Only the first of its three stages was
  at fault: it borrows scanin's recogniser, which hunts the straight horizontal
  patch edges a grid of rectangles has and a honeycomb does not. ChromIQ now
  finds the ink instead of the patch shape, so a honeycomb is no harder for it
  than a chequerboard. Measured over eight charts and 98 pictures, each page
  clean, turned 2 degrees, turned 12, noisy, on a dark cluttered bed, as an
  off-square photograph and with an edge cut off: 63 of 66 land within a quarter
  of a patch, and 20 of 22 pictures with the chart cut off are correctly
  refused. Rectangular charts cannot reach the new code and were measured
  unchanged, 64 placements out of 64.

### Faster

- **The patch set generator no longer rebuilds a set it already has.** Opening
  the generator with nothing changed rebuilt the identical patches, and the
  window ran the builder eight times doing it. At a 4000-patch fill that was
  48 seconds; it is now under half a second, and pressing Create drops from 12.4
  to 0.21. Change a setting and it still rebuilds, as it must.

- **And the first build is about four times faster, patch for patch identical.**
  9.0 seconds to 2.3 at 4000 patches. This decides which colours end up on your
  chart, so it was checked rather than assumed: 900 combinations of starting
  patches, totals, seeds, candidate counts and relaxation settings, plus the
  N-channel path at four to twelve channels. Worst difference across all of
  them: zero.

### Fixed

- **Hexagonal patches were drawn a third too wide.** In "Prioritise chart area,
  then fit patches to it", in both calculation methods, the hexagon came out
  4/3 wider than tall instead of regular, which is the flattened look Knut
  Larsson reported. "Prioritise patch size" was always right and is untouched.
  Worth knowing before it surprises you: at the same typed minimum width a
  honeycomb now fits about three quarters as many patches, because each patch is
  genuinely taller than it was.

- **The patch count over the preview told the truth about what will be built.**
  With a patch set attached the build never consults the Pages box, but the
  headline still multiplied patches per sheet by pages. On Knut's own test
  project, Pages 1 said 396 over one page and built 648 over two. Both numbers
  now read what is actually written. The same count is also refreshed the moment
  a patch set is loaded, instead of showing the previous chart's total until
  something else happened to nudge it.

- **The estimate describes the chart Generate will build.** With "Auto patch
  count" unticked it described the chart already in the preview, so it was
  always one build behind: it promised 525 and built 418, then promised 425 on
  one page while the build made 900 on two. It also never passed the count to
  the area-first layout, which sizes the patches from it.

- **The layout controls no longer jump when you change the calculation method.**
  The Calculation-method box moved 157 px and lost 157 px of width, which is why
  it read "By colum…". Nothing moves now, in any of the thirteen languages.

- **Labels in the Layout section are no longer cut off.** "Minimum patch width
  (mm):" lost the top of its first line. Across thirteen languages and both
  calculation methods there were five clipped labels before this release and
  there are none now.

- **Auto align says something true when it cannot find a honeycomb.** It used to
  tell you to drag the corners roughly round the chart and press again, which
  narrows a search that would find nothing however narrow it is.

- **A custom paper size is named by its size again, and carries Portrait or
  Landscape.** Saving a preset on a custom sheet produced a name containing
  `__custom__`, which is ChromIQ's internal marker and not a size. It now reads
  the size, so `i1Pro-100x150-600p-4pages-Portrait`. The orientation is worked
  out from the two numbers on Knut Larsson's ruling: narrower than it is tall is
  Portrait, wider is Landscape. A square sheet gets neither word, because it is
  neither. The help icon in that window explains it.

- **"Use a fixed seed" is remembered as you left it, and a chart reopens as it
  was printed.** Turning the tick off and coming back to the run turned it on
  again by itself. Worse, once it had done that, every Generate reused the same
  seed for ever, so "Randomise patch order" quietly stopped randomising. ChromIQ
  now stores whether the tick was on alongside the seed it used. Reopening a
  chart restores it exactly, from the stored seed, whether the tick is on or
  off, because looking at a chart you already made is not the same as making a
  new one. Generating after a change uses the stored seed only when the tick is
  on; with it off you get a new one each time, as you should. Charts built
  before this release have no such record, so their tick still reads as on.

- **Text along any edge of a chart is never left off again, and a collision is
  now shown on screen.** 4.2.3 left the small note down the right edge off the
  sheet when the margin was too narrow to keep the distance you had set, and
  said so only in the log. Knut Larsson's ruling reverses that: the text must
  stay visible, because otherwise you cannot tell anything is wrong. So the note
  is printed at the distance you set even when the patches reach it, and it
  prints over them if it must. The 10 x 15 cm photo card gets its identification
  line back.
- **…and the "Measured from Preview" frame says so, in red.** Whenever text runs
  into the patch area, its message field names the edge, the room the text needs,
  the room the margin leaves, and the two boxes that would fix it. It covers all
  four edges the same way: the strip letters across the top, the chart notes and
  the stamped settings down the right, the clip border content on either side,
  and the sheet text along the bottom. A chart with room to spare says nothing.
- **The warning for the strip letters and the sheet text is visible again.** It
  had been correct since 4.0, but on 2026-09-04 it moved off the panel onto its
  information icon along with the panel's explanatory notes, and an icon is only
  read if you hover it.
## v4.2.3

**Checking for updates works again on a busy network, the two photo-card charts
Knut asked for are in the Presets list, and a rule that was supposed to keep em
dashes out of the app could not see the dropdowns.** Nothing here touches the
Measurement Report; that work rides on the 4.3.0 betas.

### New

- **Two more i1Pro chart presets, for 10 x 15 cm and 13 x 18 cm photo cards.**
  Knut Larsson built them and widened the margins so there is room to start and
  finish a strip reading, which makes them slightly different from the
  Pharmacist cards of the same sizes. Both sets are offered; his are built by
  the ChromIQ layout engine and appear in the i1Pro group of the Presets
  dropdown beside the others. On the sheet they measure 7.49 mm patches over
  four pages and 8.00 mm patches over three.

### Fixed

- **"Check for Updates" said "GitHub answered 403" and gave up.** Nothing was
  wrong with ChromIQ's request. GitHub answers a limited number of update
  checks an hour to a caller with no account, and counts them against the
  internet connection rather than the person, so an office, a school, a
  household or a mobile network shares them. ChromIQ now falls back to a route
  that has no such limit, so the check simply works. When both routes are shut
  it says so in plain words, with the time it frees and a link to the releases
  page, instead of showing a number.
- **The same message was cut off, and in German the link was missing.** The
  line it is written into was pinned to a single line of text. It now wraps.
- **A second check while you were waiting forgot when the limit frees**, and
  fell back to "try again later". It remembers.
- **With no network at all the check showed the operating system's own error
  text**, untranslated. It now says that ChromIQ could not reach GitHub.
- **The note down the right of a chart ignored "Text distance from edge".**
  The setting was applied to the top and the bottom of the sheet and never
  sideways, where a fixed half a millimetre took over instead, so the text ran
  almost to the paper edge whatever you had asked for. Knut Larsson found it on
  a 13 x 18 cm card set to 4 mm, where the note ended 1.98 mm from the edge. It
  now keeps the distance you set, on the right as well: the same card now ends
  at 4.06 mm, and changing the setting actually moves the note, which it never
  did before.
- **Creating a new run gave it another run's settings.** Choosing New run does
  not copy the settings of the run you are standing on. It copies a cached
  block, and that block usually holds a different run's settings, because it is
  written only if it does not already exist and in practice it lands during the
  following build. So the block a run carried was the run before it. Knut
  Larsson reported the result: stand on a run, choose New run, press Generate,
  and the chart is not the same one. Measured on the files, the instrument
  changed, patches per strip went from 28 to 15 and one page became two. The
  panel moved the moment New run was chosen, before Generate was pressed. Now
  the live screen is written into the block first, which is what the design
  said all along. Starting from the first run of a project was always safe,
  because that is the only run whose block is its own.
- **And each run records its own settings again.** Of four runs, one recorded
  its own instrument before this and four do now. That is the half of his
  report that really did get worse after 4.1.4.
- **A note could print at 300 dpi and vanish at 200 on the same chart.** The
  distance from the paper edge is a measurement in millimetres, but the guard
  that keeps the note off the patches was counted in pixels, so the amount of
  paper it needed depended on how finely the sheet was rastered: 3.21 mm at
  150 dpi against 0.81 mm at 600. The guard is now a distance on paper too, so
  a chart with room to spare behaves the same at 200, 300, 400, 600 and 720 dpi.
  Right at the boundary it still does not: a legible line needs a minimum number
  of PIXELS, so a margin with about a millimetre to spare can still print at
  300 dpi and not at 200. Of fifty-one right margins measured between 4 and
  9 mm, eight sit in that band.
- **The same note also sat three millimetres away from the patches** and was
  centred in a strip wider than itself. It is now placed against the patch
  block, which is where there is room for it, and the line comes out larger and
  easier to read as a result.
- **Where the margin is too narrow to keep that distance, the note is left
  off.** That is deliberate, and it is Knut's ruling: the distance you set is
  kept whatever else has to give, and the remedy is to widen the margin. Of
  twenty-two chart settings measured, eighteen still print a note and the four
  that do not were all printing inside the distance they had been told to keep
  clear. One of the two new photo-card presets is affected: the 10 x 15 cm card
  has a 5 mm right margin, and once 4 mm of that is kept clear there is not
  enough left for a legible line, so its sheets no longer carry the small
  identification text down the right edge. Earlier versions printed it 0.76 mm
  from the paper edge, which is what the rule now forbids. The 13 x 18 cm card,
  with 7 mm, still prints it. Widening that margin is the remedy and it is the
  chart author's call. ChromIQ writes the reason into the log; it does not yet
  say so on screen, which is still to come. That count was measured at one
  resolution and
  it does depend on the resolution, because a very coarse raster has too few
  pixels to draw a legible line in the room that is left.
- **The rule that keeps em dashes out of ChromIQ's text could not see the
  Create Chart dropdowns.** It gathered a key that does not exist in the
  parameter file and missed the two that do, so 145 strings were invisible to
  it and 23 dropdown entries had slipped through. Those now read with a colon,
  and the rule can see them.

## v4.2.2

**A run's own settings stopped being rewritten every time you looked at it, and
the notes you type for a chart now reach the paper.** Knut Larsson found both in
one session. Selecting a run quietly replaced its stored settings with the ones
its printed chart had used, so a seed, a paper size or your choice of layout
engine could change without you touching anything, and deleting a run wrote that
run's screen into the run beside it. Separately, a long note on a chart ran off
the edge of the sheet, ignored the distance from the edge you had set, erased
any ruler markers it crossed, and on some charts was not printed at all. The CR30
honeycomb that 4.2.1 learned to turn is now turned in Guided as well, so every
user gets strips that run straight down the page.

### New

- **Guided turns the CR30 honeycomb.** A hexagonal chart built in Guided now
  stands its patches on a flat side instead of a point, the same option Manual
  offers in Expert Options. Every strip runs straight down the page instead of
  zigzagging, which is what you follow with a ruler while you read: measured on
  the printed sheet, the side-to-side wander within one strip goes from 6.01 mm
  to none at all, at the same patch size and the same ink. Manual keeps its own
  tick and is untouched. Guided also gives the CR30 a 5 mm margin where the
  other instruments use 6 mm, because a margin is the room an instrument needs
  to start and finish a strip and the CR30 is placed on one patch at a time. On
  A4 portrait that is 396 patches a sheet instead of 374.

  **A chart you built in Manual still rebuilds exactly as it was**, because
  Manual keeps the layout the chart was made with. A chart you built in GUIDED
  is rebuilt from the Guided settings instead, so rebuilding one you made before
  this release gives you the turned version rather than the sheet you printed.
  The panel warns you before you press anything: it shows the count of the chart
  on screen beside the count your settings would now produce, and marks them
  when they differ.

### Fixed

- **A run's settings were rewritten by the act of selecting it.** Choosing a run
  put its own stored settings on screen and then replaced them with the settings
  its printed chart had used, and filed those as though you had chosen them.
  Measured with nobody touching anything: a run's stored seed changed from none
  to a fixed number, and its stored paper size changed from one custom size to
  another. Your run's own settings now stay yours.
- **A run whose chart was made by the older tool lost its choice of layout
  engine.** The same fault, on one setting that was never protected: if a run's
  chart had been laid out by printtarg, the tick for "Use the ChromIQ layout
  engine" was cleared and filed as cleared, every time you selected that run.
- **A run with nothing saved yet borrowed the previous run's layout engine
  setting.** A brand new run now starts from your saved default, never from
  whichever run you happened to be looking at.
- **Deleting a run wrote the deleted run's settings into the run beside it.**
  Two runs, one set up for 111 patches and one for 648: deleting the second left
  the first asking for 648. Settings now follow their own run, and nothing is
  filed for a run that no longer exists.
- **Closing a project kept the run description and the chart notes on screen,
  and said the project had been deleted.** Both fields are cleared with the
  rest, and closing now says plainly that nothing was deleted and everything is
  still on disk. Deleting still says it was deleted.
- **A long chart note ran off the sheet.** The text was set to a size chosen
  from the width of the margin alone and then centred, so anything too long lost
  its END, which is usually where the useful part is. On a 13 x 18 cm card 4.2 mm
  of it was missing and on a 10 x 15 cm card 34.2 mm. The note is now made to fit.
- **The chart note ignored "Text distance from edge".** It started half a
  millimetre from the paper whatever that box said. It now respects it.
- **The chart note erased the ruler markers it crossed.** Not covered them: the
  note was written as a solid white strip over the finished page, so any marker
  dash inside it was gone. On one sheet a hundred pixels of marker were
  destroyed. The note is now laid over the page without rubbing anything out.
- **On some charts the note was not printed at all, and nothing said so.** With
  the side ruler markers switched on, or with the clip border on the right, there
  was no clear space left for the note and it was silently dropped from every
  page. It now knows to leave those marks alone and prints beside them, and it
  keeps off your own clip text rather than sharing the room with it: on twenty
  clip settings the note lands exactly where 4.2.0 put it, with none of your
  lines under it and none of them rubbed out. On a very narrow clip band, 10 or
  14 mm with the fuller kinds of note, there is still no room and the note is
  still dropped without a word. That is unchanged from 4.2.0, and the missing
  word is on the list.
- **A preset saved the wrong patch-set design.** Saving a preset recorded the
  design from the run's last generated chart instead of the patch set you had
  loaded, so two presets made minutes apart could carry identical designs while
  their patch sets differed, and "Load setup from preset" then offered the same
  setup twice. It now records the patch set you actually have.

## v4.2.1

**Two ready-made charts for the paper sizes photo paper is actually sold in,
and a honeycomb that can now be turned so its strips run straight. Nelson Lau
designed a 600-patch target for a 10 x 15 cm card and a 648-patch one for
13 x 18 cm, both for the i1Pro, and ChromIQ had nothing for either size before
now. A CR30's hexagonal chart gains an option to stand its patches on a flat
side instead of a point, which makes every strip run straight down the page
instead of zigzagging; its spacer becomes a ring around each patch rather than
a bar between rows; and the ruler helper markers, which a honeycomb could not
have at all, are available on both. Along the way: a project built for a CR30
stopped reopening as a ColorMunki and slowly becoming one, Preferences stopped
telling CR30 owners their instrument reads at 100 Hz, a setting you chose
stopped being thrown away when you looked at another instrument, and the patch
count for an unusual sheet size stopped being five times too high.**

### New

- **Two photo-card charts, by Pharmacist.** Create Chart, Manual, at the top of
  the i1Pro group in the Presets list and in the star overlay: a 600-patch
  target on four 10 x 15 cm cards and a 648-patch one on three 13 x 18 cm
  cards. Picking one asks for a name and copies the finished chart into the
  run, the way the other nine "by Pharmacist" charts work, so no chart is
  generated and nothing has to be laid out. Both are packed denser than
  ArgyllCMS lays an i1Pro chart out, which is what fits 600 patches on four
  small cards where printtarg needs nine sheets, at its own defaults and at the
  ones ChromIQ starts an i1Pro with alike. Both print almost edge to edge, so
  the preset says what that means for your printer before you choose it.
- **A chart preset can now be laid out for a sheet size that is not in the
  paper list.** These two are the first that are. Unlocking "Edit page layout"
  shows the sheet the chart was made for as a custom size with its width and
  height filled in, instead of quietly saying A4.
- **Straight strips: the CR30 honeycomb can be turned 30 degrees.** Create
  Chart, Manual, Expert Options, Patches & spacers, and only while the
  instrument is a CR30 with Hexagon patches on. It is off unless you turn it
  on, and it is saved with the target and inside a preset like any other layout
  setting. The patches themselves do not change: it is the same hexagon, the
  same size, stood on a flat side instead of a point, so nothing is stretched
  and each patch holds the same ink. What changes is that every second patch in
  a strip no longer sits half a patch to the side, so a strip you read patch by
  patch runs straight down the page and a ruler lies along it. The strips and
  rows come out a different length, so the number of patches on a sheet can
  move a little, in either direction, and by how much depends on the paper as
  well as on your margins, patch size and spacer settings. Measured at the
  standard settings it is 26 patches more on A2 and 24 more on Legal, against 15
  fewer on Letter landscape and 14 fewer on A4. A chart that only just fitted on
  one sheet can therefore need a second one, so check before you print. Read it
  off the "Chart layout information" panel, which shows the count for the layout
  you actually have.
- **Ruler helper markers work on a hexagonal chart.** They were refused on any
  honeycomb, on the grounds that it has no straight rows to lay a ruler
  against. It has: a honeycomb's patch centres sit on straight lines, and on
  any page one of the two page axes is one of them. The comb that lines up is
  drawn and the other is greyed with the reason, and which is which follows the
  turn above. This reaches the SpectroScan's honeycomb too, which had no
  markers before either.
- **A honeycomb's spacer is drawn around each patch instead of between rows.**
  Switching Spacers on for a hexagonal chart used to paint a bar across the
  sheet between one row and the next, which covered three quarters of the point
  of every patch above it and pulled the diagonals apart into slivers of bare
  paper. It is now a ring around each patch, which separates all six of its
  neighbours instead of two, and each of the six sides takes its own colour
  against the patch it faces, so "Black & white" still means black and white.
  Two patches that touch share one spacer on the side that touches. Because the
  ring comes out of the patch's own area rather than out of the page, switching
  spacers on no longer costs you patches: a sheet that held 9 strips of 26 with
  them off still holds 9 strips of 26 with them on, where it used to drop to 23.
  **A hexagonal CR30 project rebuilt with spacers switched on will lay out
  differently from before** for that reason; rectangular charts and the
  SpectroScan are unaffected.

### Fixed

- **The Linux build had no languages in it, and neither Linux nor Windows had
  the bundled scanner targets.** ChromIQ ships thirteen languages and a set of
  ready-made scanner charts, and the packaging list that says which files go
  into a build had drifted apart between the three platforms: the macOS build
  carried both, the Windows one carried only the languages, and the Linux one
  carried neither. Nothing announced it. On Linux the language list in Settings
  simply offered English and nothing else, and on Linux and Windows the scanner
  targets that Scanner Profiling offers were not there to open. Both are in all
  three builds now, and a check keeps the three lists level so a file cannot go
  missing from one platform again without somebody saying why.
- **A project built for a CR30 came back as a ColorMunki, and then became
  one.** Opening it restored the Create Chart row for the instrument you built
  with, and then the layout panel loaded either the run's own stored layout or
  the one "Save as Defaults" had left behind, and that overwrote the
  instrument. Whatever was showing was then filed as the project's own answer
  the next time anything was written, so the wrong instrument stuck and
  supplied the next open. Projects already carrying the wrong instrument are
  not repaired: correct the instrument once in Create Chart and it stays.
- **A setting you chose was thrown away by looking at another instrument.**
  "No strip-length limit" and "Triple density" were silently unticked when an
  instrument that has no such option was selected, and the loss was written
  into the run. They now come back with the instrument they belong to. The
  "Double density" / "Hexagon patches" box, which is a different option on
  each instrument, keeps its own answer for each of them, so hexagons chosen
  for a CR30 can no longer arrive on a ColorMunki as the double density that
  needs the measuring rig.
- **Preferences said a CR30 takes 100 readings a second, "from its
  specification".** That was the i1Pro's figure, and a CR30 takes one reading
  each time you press its button. The row now says so, and its information
  button explains what the instrument really does and that nothing on that row
  affects how a CR30 is read.
- **The patch count for an unusual sheet size could be wildly wrong.** Asked
  how many patches fit on a sheet ChromIQ has no measurement for, it searched a
  range that started above the real answer, never found anything, and then
  reported the guess it had started from. It said 443 for a 10 x 15 cm card
  that holds 90, 443 for a 13 x 18 cm one that holds 169, and 443 for a
  6 x 9 cm wallet print that holds 16. It now searches from a single patch, so
  every sheet an instrument can lay a strip on gets a measured answer, and
  every paper ChromIQ already had a measurement for is unchanged to the patch.
  One case is still open and is a different problem: on a sheet too small to
  hold even one patch, ChromIQ still shows a number instead of saying the paper
  does not fit the instrument.

### Documentation

- The licensing notes now describe the eleven bundled "by Pharmacist" charts
  properly: they are Nelson Lau's own work, sent as finished files rather than
  generated from a recipe in this repository, and he is credited by name.

## v4.2.0

**ChromIQ can now measure a chart with a CR30, the first instrument it drives
itself instead of handing to ArgyllCMS. The scanner and camera window asks what
the profile is for and sets itself up for that job. There is a third appearance,
Neutral, for anyone who would rather the app did not use colour to say things.
And a long list of faults that had been shipping for months is gone: a
measurement lost when you quit, an under-exposed scan that built a bad profile
and then rated it best of the run, a Windows driver installer that had never
installed a driver, and a "Save As" in the patch editor that handed back a
different chart.**

Eleven betas, folded into one list. Everything below is measured against 4.1.4.

### New

- **ChromIQ measures a chart with a CR30.** It is a low-cost spectrophotometer
  with no ArgyllCMS support of any kind, so finding it, identifying it,
  calibrating it and reading a patch are all ChromIQ's own work, over USB and
  over Bluetooth. It calibrates the instrument for you, showing both steps as a
  picture with the current one marked, and offers the dark reference as a tick
  box because a CR30 has no black tile. It also says plainly what it cannot do:
  a white calibration cannot be checked by software, because the instrument
  reports the same value whatever is under the cap. Read single patches works
  with a CR30 too. The instrument was reverse engineered on real hardware, and
  the protocol notes, the captures and the experiments that turned out wrong are
  public at https://github.com/itsab1989/chromiq-cr30-research. Used so far on
  macOS over USB and over Bluetooth and on Windows on ARM over USB, each with a
  real instrument and a real chart, and over Bluetooth on Windows 11, where a
  user reported connecting, calibrating and measuring without trouble. Linux
  should work and nobody has tried it.
- **A magnet at the measuring opening can no longer spoil a reading in
  silence.** A magnet makes a CR30 take a white calibration instead of a
  measurement and hand back its stored white-tile value, which looks like an
  ordinary patch colour, and a laptop lid, a fridge door or the instrument's own
  cap will do it straight through a sheet of paper. ChromIQ learns your own
  instrument's tile value (one press with the cap on over USB, two over
  Bluetooth), files it against that instrument so a second CR30 never inherits
  the first one's, then refuses such a reading, stops the measurement and offers
  to recalibrate on the spot. Everything measured before that moment is already
  saved. Over Bluetooth there is no equivalent signal, so use the cable if you
  have it.
- **Space, or Enter, takes the reading**, once your instrument's tile is
  learned. That is not only convenience: pressing the instrument's own button
  moves it by about ten times its own measurement noise, 0.5 %R against
  0.05 %R, both measured, so keeping it still is measurably more accurate.
- **See where the instrument will sit.** A CR30's 33 mm body hides the patch the
  moment you lower it, so the measurement preview now draws that body to scale,
  dashed, on the patch you are being asked for: line it up on screen, note which
  neighbours it covers, and put the instrument down so those same neighbours are
  evenly covered. A second, much smaller circle appears only when there is a
  problem, the 4 mm measuring opening, shown when the patch is too small for it.
  Both figures come from the manufacturer's own specification.
- **A Bluetooth report, for when the instrument will not connect.** Tools ▸
  Instruments. It separates the three cases (your computer's Bluetooth sees
  nothing, something is offering the service a CR30 uses, ChromIQ's own search
  accepts it) and writes a file you can send. It never asks the instrument to
  measure or to calibrate.

- **Twenty ready-made CR30 charts, from Knut.** Ten on A4 and ten on US Letter,
  from 77 patches on one sheet to 1,260 across three, eight of them hexagonal so
  that more round patches fit the page. They sit in their own CR30 group in the
  Presets dropdown and in the built-in presets bubble. Picking one builds the
  chart straight away: the colours are fixed, and every layout setting can still
  be changed.

- **Neutral, a third appearance.** A designed greyscale scheme rather than Light
  with the colour turned down: one accent value, five-cell rules where the tab
  hues used to be, and every icon redrawn to read without colour. Choose it in
  Preferences beside Light and Dark, which are unchanged, checked view by view.
- **The scanner and camera window asks what the profile is for.** Three choices:
  an everyday scanner or camera profile, a profile so the scanner can stand in
  for a measuring instrument, and a printer profile measured with that scanner.
  Picking one sets the profile type, the quality and the white point handling to
  suit it, so the three settings that decide whether the profile is any good are
  not something to remember. They also follow the size of your target: under 100
  patches ChromIQ starts from shaper plus matrix at Medium quality with "Map
  chart white to white", at 100 and above from the XYZ table at High with "Scale
  white to a perfect white surface". Nothing is locked, settings you saved
  yourself are never moved, and the window says which setting differs rather
  than changing it back.
- **Auto align, in the scanner and camera window.** Press it and ChromIQ tries
  to place the grid on the chart's patches for you, turning it the right way up
  if the scan was made sideways. It is an addition, not a replacement: nothing
  runs until you press it, one press puts your corners back exactly, and when it
  is not confident it says so and moves nothing rather than guessing. It works
  on all 25 bundled targets. On photographs it is much weaker, and dragging the
  corners roughly around the chart first is what makes it work on a cluttered
  desk.
- **The scanner and camera window is two panels.** The preview and its controls
  moved to the right, so the twelve wheel-turns of scrolling it used to take to
  reach the last control are now none, and it fits a 1280 screen in the twelve
  languages it was measured in. The preview takes the space the window gives it
  instead of staying pinned at its minimum, and the six buttons under it are
  grouped by what each one acts on.
- **Windows: one place to get an instrument driver.** For ArgyllCMS's supported
  devices and for the CR30's USB bridge. ChromIQ checks what is bound, offers
  the right package, asks for consent before anything elevated happens, says
  what it changes on your machine before you click, and says what it did
  afterwards.
- **"Show row numbers", on any chart.** ChromIQ has always printed a number
  beside each row on a SpectroScan chart, which together with the letters along
  the top lets you find one patch among several hundred the way you find a
  square on a map. There is now a checkbox for it in the layout panel, next to
  "Show strip indicators", for every instrument. Every chart you have already
  made looks exactly as it did: the setting starts out as "whatever this
  instrument normally does". Switching it on reserves 7.5 mm down the left edge,
  which the patch estimate and the built chart both take into account.
- **Check & Refine is a proper import door.** Browse for a measurement that is
  not in one of your projects and ChromIQ asks where it belongs, in the same
  window Build Profile uses; it used to make a project without asking. A third
  answer, "Just check it where it is", copies nothing, makes no project and
  writes the report next to the file, and the window says what that costs you.
- **A profile keeps its accented name.** A profile called Müller-Prüfdruck used
  to arrive as M?ller-Pr?fdruck in Windows' colour management, because the ICC
  field ArgyllCMS fills cannot hold an accent. ChromIQ writes the name into the
  field that can, and reads it back in its own Profile Info window.
- **The ColorMunki's dial is drawn.** Both calibration windows show the wheel
  turned to the mark that window is asking for, so the two cannot be confused.

- **The scanner and camera help is written as steps, with the reasoning kept
  aside.** Both printable cards are built around the three scenarios: the steps
  are what to click, and the longer explanations sit under them as notes you can
  open if you want them. On paper every note is printed, because a sheet has
  nothing to click.

### Changed

- **The scanner's Profile type control no longer says something nothing
  measured.** Four hundred profile builds on two targets, scored only on patches
  the fit never saw, settled where each type wins: shaper plus matrix below
  about a hundred patches, a lookup table above it. The help says so and points
  at where you can read your own patch count. The Lab table clips anything
  lighter than the chart's own white, so the XYZ one is marked as the
  recommended lookup table.
- **The white point options say which profile types they suit** rather than one
  of them being called the default, because that default costs real accuracy on
  the two matrix types. "Restrict white, black and primaries" now shows as
  ticked when your white point choice includes it; the flag was always being
  sent and the box did not say so. What is stored stays your own value.
- **Every warning, information and question sign in the app is ChromIQ's own.**
  The platform's signs were still showing in 70 places across 13 files. All
  three are drawn for Light, Dark and Neutral, and Neutral stays hueless.
- **Explanation has left the Create Chart sections for the ⓘ it belongs to.**
  Four blocks of standing text now ride on the information icon of the control
  they describe, with the first line also in the hover tooltip. 246 px of
  vertical space returned in English, 262 in German, and the panel did not get
  wider in any language.
- **Patch size and Patch scale have moved into Basic**, next to "Prioritise
  patch size", where the help has always said they were.
- **The chart legend fades out when you point at it**, so you can see the
  patches underneath. On a chart whose patches run to the paper's edge it has to
  rest on the last row, and it now simply gets out of the way.
- **An unmeasured calibration chart is treated as an experiment.** Replace one
  and it is not kept, the way a profile run's chart is not kept; a calibration
  that has been measured is always archived to the project's "cal/old" folder.
  The window says which of the two is about to happen. Before this it promised
  to keep a chart and then deleted five files.
- **The scanner window checks that what it read is the chart you meant.** It
  compares the reference against the chart, the read against the reference, and
  looks for clipping, before it builds anything.
- **A preset no longer names your project after itself.** Loading a built-in
  preset with the name box empty used to name the project after the preset, so a
  folder, the name printed on the chart and the finished ICC could all end up
  called something like "i1Pro-A4-162p-1page-Portrait-w7.5mm". ChromIQ asks you
  for a name, in a window that takes the answer and builds the chart.
- **The bundled CMYK profile is no longer Adobe's.** ChromIQ was redistributing
  `USWebCoatedSWOP.icc`, which Adobe's licence does not permit. It is replaced
  by ArgyllCMS's public-domain equivalent.
- **Your log reaches about three times further back.** A debug line recorded
  every help icon the app built, around three fifths of everything ChromIQ
  wrote, and pushed the entries that diagnose real faults out of the file.
- **Return no longer presses the button that discards a chart**, and the Tools
  menu is capped and scrolls instead of growing past the bottom of smaller
  screens.

- **The profile Algorithm list is two entries, and both of them work.** It had
  eight. Five of them could never build a printer profile: ArgyllCMS builds a
  printer profile as a lookup table or not at all, and colprof refuses a gamma,
  shaper or matrix model for one before it has read a single measurement. A
  sixth, "XYZ cLUT + matrix", built a file identical to plain "XYZ cLUT",
  because the matrix it promised is thrown away for a printer. What is left is
  "Lab cLUT" and "XYZ cLUT". The gamma, shaper and matrix models are not gone
  from ChromIQ: they suit a scanner or a camera, and the scanner and camera
  window still offers them there, where they work.
- **Three of those entries also named the wrong algorithm.** colprof's own
  names are `s = shaper+matrix`, `G = single gamma+matrix` and
  `S = single shaper+matrix`; ChromIQ called them "Single gamma + matrix",
  "Gamma + matrix (forced)" and "Single gamma + matrix (forced)". "Single" in
  ArgyllCMS means one tone curve shared by all three colour channels, not
  "forced", and the entry ChromIQ labelled as a gamma model was the shaper one,
  which ArgyllCMS calls the better of the two. The scanner window's names were
  right all along.
- **If a project of yours was saved with one of the entries that has gone, it
  still opens, and ChromIQ tells you what it did.** "XYZ cLUT + matrix" becomes
  "XYZ cLUT", and the profile that builds is unchanged, because for a printer
  the two were the same file. Anything else becomes "Lab cLUT", with a line
  saying the stored setting could not build a printer profile at all. Nothing
  is changed behind your back and nothing is thrown away.
- **The scanner and camera window no longer offers "Shaper + matrix" or
  "Matrix only" while "Profile my printer from this scan" is ticked.** That
  tick makes it a printer profile, so the same ArgyllCMS rule applies. With the
  tick off, all four types are there as before.
- **Quality is no longer greyed out for the shaper and matrix profile types.**
  It was greyed out and then sent to ArgyllCMS anyway, so it was doing
  something you were told it did not do and could not change. It does apply:
  for a lookup table it sets the table's resolution, and for the shaper and
  matrix types it sets how finely the tone curves are fitted. Measured, it
  changes the profile for every type.
- **The twelve translations were read end to end, and the English was corrected
  where they found it wanting.** Translating a string means reading it, which
  is a review nobody else performs, and it turned up things no test could see.
  The CR30 patch instruction said *"Take the magnetic cap off the measuring end
  first, with the cap on, the CR30 reads its own white tile"*. Read past the
  second comma and "with the cap on" attaches to taking the cap off. Five more
  sentences ran two clauses together on a comma. A help card told you to tick
  "Also save scanner-profiling files" when the box says *for this chart* too,
  and another quoted "Sides" and "Top/bottom" for boxes that read *Sides
  (vertical)* and *Top/bottom (horizontal)*. One window was titled "Check the
  dark calibration" over a body about the dark reference, while the rest of the
  app calls that act a black calibration. The connection-lost line said
  `[WARN]` where the line under it says `[ERROR]`, and the app was evenly split
  between the two spellings. And "Unexpected Color
  Response" is now "Unexpected Colour Response", which is how the app spells
  colour everywhere else, including in the help card that quotes this window.
- **A help card no longer names a control in English in a window that renames
  it.** The folder guide tells you what printcal's "Re-calibrate" and "Verify"
  modes compare against, and ten of the twelve languages had left those two
  words in English, so a German reader was told to look for a control that
  reads *Nachkalibrieren* on screen. Four smaller cases went with it, and the
  log tag is now English in every language rather than translated in some
  strings and not others in the same log.

### Fixed

- **Tools ▸ Build profile with scanner or camera sits still when you press a
  radio.** Switching "Create profile using:" between a ChromIQ chart and a
  bought target resized the whole window, from whatever height you had dragged
  it to back to the height it opens at: 700 px became 936 in English and 952 in
  German. The same click also slid both of those radios 79 px down the column
  (94 in Russian), because the explanation of why the printer scenario is not
  offered for a bought target appeared above them. The explanation is still
  there, in full; it now appears below the radios, where it cannot push them,
  next to the option it tells you to choose instead.
- **The usage-scenario help is one line each, with the rest behind the ⓘ.**
  Three paragraphs under three radios took 150 px off the top of the left
  column. Every word of them is now behind the ⓘ beside "Usage scenario: what
  is this profile for?", and the three lines that stayed still say which
  scenario to pick and that the second one builds the profile the third one
  needs. The left column is 105 px shorter, and the window is narrower in five
  languages as well: German 709 px to 662, Italian 707 to 663, Dutch 681 to
  661, French 706 to 668, Spanish 697 to 679.
- **Opening the Advanced section no longer widens the window.** It never did
  before, but only by accident: the gloss paragraphs happened to be wide enough
  to absorb what the Advanced editor needs. With the glosses down to one line,
  five languages would have grown by up to 54 px on a disclosure. The pane is
  now sized for the section it will have to show, and is still narrower than it
  used to be in every language.
- **Two frames under the chart preview no longer touch the edges of the pane.**
  The "Measured from Preview" frame sat flush against the panel separator and
  "Chart layout information" flush against the right edge of the window. Both now
  keep a 16 px gap, which is the inset the rest of that tab already uses. The
  preview above them is unchanged.

- **A measurement is no longer lost when you quit.** Closing ChromIQ during a
  measurement killed the reader, and the reader only writes its file on a clean
  exit, so the reading was gone with no warning. Quitting now asks, the way
  every other way out of a session already did.
- **"Save and stop" saves.** It was sending the reader a key it rejects, so the
  session never ended and nothing was written. "Keep measuring" now keeps
  measuring instead of stranding the session.
- **A single corrupt byte in a measurement no longer destroys it.** One zeroed
  byte in a `.ti3` made ChromIQ read the whole file as a different encoding and
  replace it with nonsense.
- **The optional calibration window no longer closes ChromIQ**, and its "Skip
  this step" button now does something. Both faults appear only with an
  instrument that offers optional calibration, such as a SwatchMate Cube, and
  both took the measurement in progress with them.
- **Importing a measurement can no longer end the app.** Four separate causes: a
  folder ChromIQ cannot write to, a disk that is full, a drive or share that has
  gone away, and a project whose own `project.json` has been damaged. Each now
  says what went wrong and leaves everything as it was.
- **A measurement can no longer be filed into the wrong project.** Picking a
  folder whose name contains something like a space (a Finder duplicate, an
  unzipped hand-off, a Dropbox conflicted copy) used to make an empty project of
  a slightly different name and then complain that it had no chart in it. A
  project behind a symlink, on an external drive or on a NAS could take the
  measurement into whatever project happened to be open instead.
- **A measurement refused as not belonging to the chart no longer leaves a run
  behind**, under a window saying nothing had been changed. The same check now
  covers the other road into a run: choosing an existing run that happens to
  hold no chart used to accept anything at all, in silence.
- **A print that never happened is no longer recorded as one.** A sleeping
  printer or a cancelled dialog left a record saying the sheet had been printed
  through the profile, which then silently changed the yardstick every dE in the
  report was measured against. That record also travels with the chart when a
  run is duplicated; it used to be dropped, so the guard that asks whether the
  sheet was converted when it was printed stopped firing on the copy.
- **A measurement report that could not be saved said nothing at all**, while a
  report that saved announced itself, so the failure looked exactly like
  success. It now says so, and says first that the measurement itself is safe.
- **Saved measurement reports were re-graded by whatever the thresholds say
  today.** A report is a record of a judgement made on a day; it now keeps the
  thresholds it was judged with and the verdict it was given.
- **A refine-strips list is no longer overwritten in place.** It was written
  under one fixed name, so re-checking a run destroyed the list from the check
  before it. They are numbered now, like the quality reports beside them, and a
  file written by an older version is left exactly where it is.
- **The scanner and camera window opened on a pair its own dropdown calls
  wrong.** With nothing loaded yet, the everyday scenario was lit over Shaper +
  matrix and "Scale white to a perfect white surface", the entry marked "best
  for cLUT profiles"; only clicking another scenario and coming back put "Map
  chart white to white" under the matrix type. A fresh window now opens on the
  everyday settings for a small target and says so once in its log, a chart
  or target still refines all three from the patch count, Restore defaults
  restores that same pair, and a hand edit of the white point with nothing
  loaded is named in the note. Settings you saved with "Save as Defaults" are
  still never changed; a saved record that carries no white point entry at
  all, which a save on an untouched window used to write, is shown with the
  entry that pairs with the saved profile type until you save again. Reported
  by Knut on the first open of the window.
- **A run with no settings of its own opens on your saved defaults.**
  Selecting a run made before 4.1.5, or a run that was created without a
  chart, used to leave the previous run's instrument, paper, layout mode,
  indicator checkboxes, stamp option, Guided settings and gamut options on
  screen, and then store them as that run's own. Choosing "New run" in the run
  bar is unchanged: it still starts from the run you were on, so a new run is
  "like the last one, with one change".
- **An under-exposed scan built a profile with no warning, and the app rated it
  best of the run.** Measured at 21.7 dE out. The scan is now judged before it
  is trusted, and one too dark to profile from says so instead of producing a
  plausible, wrong profile.
- **A sheet photographed ten degrees off square was accepted as correctly
  placed.** Keystone is measured against a limit now rather than assumed away:
  328 correct placements separate cleanly from 106 wrong ones.
- **The alignment diagnostic drew no outline**, so a correct read looked
  misaligned; zooming it interpolated away the very edges being judged; and a
  refusal could not be diagnosed from the log. All three now say what happened.
- **A scan that is not the target you chose, an unreadable reference, and a
  scanin diagnostic image loaded as a scan** each said nothing, or blamed the
  wrong thing. Each now names what it found. The profile self-check also had no
  floor and no guard against a meaningless number.
- **The scanner white-point default clipped every original brighter than the
  chart's own board.** New scanner profiles start from a better default, and the
  help no longer says "1.00 makes no change", which is the opposite of what it
  does. Nothing in ChromIQ used to say that a scanner profile meant to stand in
  for a measuring instrument must be built for that purpose; it does now.
- **"Save As…" in the patch editor turned a chart ChromIQ had laid out into a
  different chart.** A change made in June switched the editor's ChromIQ layout
  engine off without anyone noticing, so the saved chart came back with extra
  fill patches, a different strip grid, and without the sidecar that records its
  layout, which the measuring path reads. Measured on a 525-patch i1Pro chart:
  525 patches became 528 and a 21 by 25 strip grid became 24 by 22. It now saves
  back identical, patch for patch and strip for strip. "Apply / Save ▸
  Overwrite" was never affected. If you kept a chart saved this way, save it
  again from the editor to get the layout back.
- **An i1Pro chart lost its automatic bidirectional reading whenever the project
  was reopened.** The instrument a chart names is written into the chart file by
  the layout stage, and after a reopen ChromIQ looked for it in the wrong file
  and found nothing, so the i1Pro family lost the setting that lets a strip be
  swiped either way, the preview's bidirectional arrow was wrong, and the pace
  row fell back to the i1Pro minimum sample count.
- **"Prioritise chart area" now honours your left margin.** The 7.5 mm band that
  carries the row numbers was reserved outside it in every mode, so a 1 mm
  margin put the first patch at 8.5 mm. It sits inside the margin now, in the
  one mode whose whole contract is that the patch area is exactly the margin
  box, and the panel warns when the margin is too tight for the numbers. The
  margin readout also says what it measures, "Left (to first patch)", and
  explains the two things that legitimately sit in that space.
- **A hexagonal patch was reported smaller than it prints.** The layout panel
  gave the row pitch as the patch height, so an 11.3 mm hexagon was listed as
  11.3 by 9.8 when it actually stands 13.1 mm from point to point. Hexagons
  interlock, so the pitch is real and useful, but it is not the patch: the panel
  now gives the patch size, and a separate "Row pitch (mm)" line for honeycombs.
  Nothing about the charts themselves changed, only what was reported.
- **On a hexagonal chart, two layout controls did nothing and did not say so.**
  With the strips pinned, neither "Patches per strip" nor "Minimum patch height
  (% of width)" could change the chart, because a honeycomb interlocks: its
  height follows from its width, and the strip count already decides the size.
  Both are locked where they cannot work, with the reason on the row's
  information button, and both stay live where they genuinely do something.
- **The seed box read 0 while the chart on screen had been built with something
  else.** With "randomise patch order" on and no fixed seed asked for, the
  engine drew its own seed and nothing carried it back to the box, and 0 is a
  valid seed rather than a placeholder, so the box was reporting a wrong answer
  as fact. The seed itself was never lost: it is written into the chart file,
  the chart's sidecar and the build log, and all three always agreed.
- **Row numbers fit the row they name.** On a tall chart the automatic size was
  taken from the patch width, so the numbers printed over each other into an
  unreadable ladder. They also stay inside the "Text distance to edge" limit
  instead of walking to the paper's edge on charts with more than ninety-nine
  rows.
- **A flagged patch keeps its whole red ring** on a hexagonal chart, where the
  neighbouring patch used to be painted over part of it; **loading a new chart
  no longer shows the previous chart's measurements**; and **the legend no
  longer lands at the top of the sheet**, over the column letters, on charts
  whose strip geometry is not recorded.
- **Windows: a project name that was accepted and then could not be written.**
  Names of about 111 to 120 characters passed the name box and then failed when
  ChromIQ wrote the chart, because Windows limits the whole path rather than
  each folder name. The limit is worked out from the longest file ChromIQ
  actually creates, and a project you already have opens whatever it is called.
  A name too long for the filesystem is now refused with an explanation instead
  of failing halfway and leaving a half-made project behind.
- **Two projects whose names differ only in capitals no longer overwrite each
  other's chart.** ChromIQ kept the name you typed while the folder kept its
  own, so one run could hold two charts, each invisible to the other.
- **A bracket in a project's folder name no longer hides its chart**, and an
  asterisk no longer lets one project claim another's files.
- **A project with an umlaut can be opened after a trip through a backup drive
  or a Windows machine.** Older Mac disks, and Windows, store accented names
  differently from a modern Mac, and ChromIQ used to find none of the project's
  files afterwards while telling you the chart was missing. On Windows it could
  be worse than invisible: a different chart was used in its place.
- **Everything ChromIQ writes now names its encoding**, so a file written on
  Windows and read on a Mac, or the reverse, arrives as what was written. This
  is GitHub issue #178.
- **On Windows, every measurement lost its own bookkeeping.** ChromIQ's
  measuring engine reports what it is doing as it goes, and a Windows chart path
  like `C:\Users\…` was written into that channel without escaping, so the
  message carrying the strip map and the patch count was thrown away silently,
  on every measurement. macOS and Linux were unaffected, because their paths
  have no backslashes.
- **Windows: the "Install USB Driver…" button had never installed a driver.**
  Not for any of the 28 supported instruments, not on any architecture, not
  once. It passed an option the tool it runs does not have, so that tool printed
  its usage text and exited cleanly, and ChromIQ read that as success and
  reported an installed driver every time, having installed nothing. It named no
  destination either, so anything it did extract went wherever the elevated
  process happened to start; and an instrument that still had a driver recorded
  against it from a different USB port made ChromIQ believe the device was ready
  and never offer to install anything at all. Found by testing that path against
  real hardware for the first time.
- **Windows: ArgyllCMS cannot use WinUSB, and ChromIQ told users to choose it in
  seven places.** An instrument bound to WinUSB is invisible to ArgyllCMS. The
  driver helper installs libusb-win32 now, and the Zadig instructions no longer
  point at the one driver that cannot work. If you followed the old advice, the
  helper puts it right: rebinding was tested on an X-Rite i1Studio, from
  `** No ports found **` back to a working instrument. ChromIQ also refuses
  outright to install WinUSB on a USB-serial instrument, whatever asks it to.
- **A project whose name ends in an underscore and digits silently lost its
  exports**, and **the ICC filename and the description embedded inside it
  disagreed** when no description was given.
- **A window can no longer open taller than your screen and take its buttons
  with it.** Long messages are widened rather than stretched, anything left over
  goes behind "Show Details", and no message window, tool window or patch editor
  can open past the edge of the usable screen. The patch editor opened 1280 by
  820 whatever screen it was on, which put Apply / Save… and Close under the
  bottom edge of a smaller laptop, and three controls in the scanner window
  opened past the bottom of the screen for the same underlying reason: a window
  was placed before it was sized, and nothing put it back.
- **The app no longer crashes when a tool window is opened** after a spot read
  ends badly, and a scroll bar that was crashing the app outright in some
  windows is fixed.
- **"Build anyway" was drawn as "uild anywa"** in three windows that built their
  own buttons and never called the helper that has fitted them since #130, and
  **four instruction labels were painted in the one colour that cannot carry a
  word**: 1.25:1 in Light and 1.02:1 in Dark, against the 4.5:1 that AA asks
  for. Now 13.6:1, 5.1:1 and 12.1:1.
- **Fourteen German sentences named buttons that do not exist**, including all
  three buttons of the window that decides whether your measurement is kept, and
  **four languages could not say where a measurement was running**: Italian,
  Portuguese, Polish and Russian glued a preposition to a translated label and
  produced ungrammatical text. Each language now supplies the whole sentence.
- **A chart whose paper size is larger than printtarg can lay out no longer
  answers with a wall of usage text.** The two custom paper boxes also offered
  sizes up to 9999 mm, and printtarg stops at 4000; both agree with the tool
  now, and the values ChromIQ sends are checked against what printtarg accepts
  before it is started at all. When a tool does refuse a chart, the patch editor
  says what happened in ChromIQ's own words and quotes the one line of the
  tool's answer that means something, instead of showing you the raw output.
- **Layout settings restored from a chart folder are range-checked**, not only
  checked for the right names, so a hand-edited or damaged `meta.json` cannot
  pass a value the tool refuses.

- **A profile build that ArgyllCMS refused for this reason produced no
  message.** It wrote no profile, opened no window and left one line in the
  log. It now says what happened and what to change. This is the same silence
  the beta 11 note described for a setting that never existed, and it was still
  there for five settings that do.
- **The "estimate" column described the chart you had before, not the one on
  screen.** Generating a chart, or picking a preset, left the estimate showing
  the previous chart's patch count and strip count, so loading two presets one
  after the other looked as though the two columns had swapped. Both columns now
  follow the chart in front of you. The charts themselves never changed.

### Documentation

- **`THIRD-PARTY-NOTICES.md` states the terms for everything ChromIQ ships**,
  measured per file rather than assumed. The bundled scanner targets are marked
  AGPLv3, matching ArgyllCMS, whose patch geometry they carry. No recognition
  file changed, and ChromIQ itself remains GPLv3.
- **`docs/cr30_platform_support.md` is the CR30 page**: what each platform
  needs, what has been tried on hardware and what has not. On Windows the
  instrument is reached through a serial driver, not WinUSB; macOS needs
  nothing; on Linux the driver is in the kernel and your user needs permission
  to open the serial port.

## v4.1.5-beta.11

**Opening Tools ▸ Edit / create chart patch set on a CR30 chart stopped the
window with fifty-one lines of ArgyllCMS usage text, in a box three hundred and
fifty pixels taller than the screen, with its only button off the bottom.** It
happened on every open, from either door, and there was nothing the user could
do inside that window to get past it.

Hunting that down turned up something quieter and worse: a line changed in June
had switched the patch editor's ChromIQ layout engine off without anyone
noticing, so "Save As" on a chart ChromIQ had laid out handed back a different
chart.

The rest of this release comes from a beta 10 review: the scanner and camera
window now asks what the profile is for and sets itself up for that job, and
three layout controls that quietly ignored what you typed on a hexagonal chart
now say so.

### New

- **The scanner and camera window asks what the profile is for.** Three
  choices: an everyday scanner or camera profile, a profile so the scanner can
  stand in for a measuring instrument, and a printer profile measured with that
  scanner. Picking one sets the profile type, the quality and the white point
  handling to suit it, so the settings that decide whether the profile is any
  good are not something to remember. Nothing is locked. Change a setting
  afterwards and the window says which one differs rather than changing it back.
- **Those three settings are also chosen from the size of your target.** Under
  100 patches ChromIQ starts from Shaper + matrix at Medium quality with "Map
  chart white to white"; at 100 and above from the XYZ table at High with "Scale
  white to a perfect white surface". Settings you have saved yourself are never
  moved, and the window tells you when it is leaving them alone.

### Changed

- **The white point options say which profile types they suit** rather than one
  being called the default, because the previous default costs real accuracy on
  the two matrix types.
- **"Restrict white, black and primaries" now shows as ticked** when the white
  point choice includes it. The flag was always being sent; the box did not say
  so. What is stored stays your own value.

### Fixed

- **The patch-set editor could not be opened on a CR30 chart.** ChromIQ asked
  printtarg to draw the preview, and printtarg has no code for the CR30, so it
  refused the chart and printed its whole usage text. ChromIQ lays CR30 charts
  out itself, and the editor now does the same instead of asking a tool that
  cannot. Charts ChromIQ laid out are drawn by ChromIQ everywhere, and the
  values that go to printtarg are checked against what printtarg actually
  accepts before it is started at all.
- **"Save As…" in the patch editor turned a ChromIQ-laid-out chart into a
  different chart.** The saved chart came back with extra fill patches, a
  different strip grid, and without the sidecar that records its layout, which
  the measuring path reads. Measured on a real 441-patch chart: it now saves
  back identical, patch for patch and strip for strip. "Apply / Save →
  Overwrite" was never affected. If you kept a chart saved this way, save it
  again from the editor to get the layout back.
- **A message window could open taller than your screen and take its buttons
  with it.** Long messages are now widened rather than stretched, anything left
  over goes behind "Show Details", and no message window can open past the edge
  of the usable screen. macOS could not rescue the old one: a window that tall
  does not fit anywhere.
- **The patch editor window itself opened 1280 by 820 whatever screen it was
  on.** On a smaller laptop that put Apply / Save… and Close under the bottom
  edge. It now opens no taller than the screen can hold.
- **When a tool refused a chart, the patch editor showed you the tool's raw
  output.** It was the only window in ChromIQ that did. It now says what
  happened in ChromIQ's own words, quotes the one line of the tool's answer that
  means something, and leaves the rest in the log.
- **"Matrix only (forced)" in the profile Algorithm list could never build a
  profile.** ArgyllCMS's colprof has no *forced* matrix setting: choosing it
  produced no profile, no message and one line in the log. The entry is gone.
  (Corrected after publication, because this note first said colprof "has no
  such setting" and that reads wider than it should. colprof does have a plain
  matrix-only algorithm and ChromIQ offered that one too; what never existed
  was the "(forced)" variant. And matrix only was not the only entry in that
  list that could not build a printer profile: see the next release.)
- **A chart whose paper size is larger than printtarg can lay out gave the same
  wall of text.** The two custom paper boxes also offered sizes up to 9999 mm,
  and printtarg stops at 4000. Both now agree with the tool.
- **The Create Chart command preview showed CR30 users a command that cannot be
  run.** ChromIQ never ran it; the line on screen simply described the wrong
  thing.
- **A hexagonal patch was reported smaller than it prints.** The layout panel
  gave the row pitch as the patch height, so an 11.3 mm hexagon was listed as
  11.3 x 9.8 when it actually stands 13.1 mm from point to point. Hexagons
  interlock, so the pitch is real and useful, but it is not the patch: the panel
  now gives the patch size, and a separate "Row pitch (mm)" line for honeycombs.
  Nothing about the charts themselves changed, only what was reported.
- **On a hexagonal chart, two layout controls did nothing and did not say so.**
  With the strips pinned, "Patches per strip" could not change the chart, and
  "Minimum patch height (% of width)" could not either: a honeycomb interlocks,
  so its height follows from its width, and the strip count already decides the
  size. Both are now locked where they cannot work, with the reason on the row's
  information button, and both stay live where they genuinely do something.
- **Three errors in the scanner window's printer-mode help.** A scanner profile
  used as a measuring instrument can be built from a chart you made in ChromIQ,
  not only from a bought target; choosing the XYZ table does not switch on Force
  Absolute Colorimetric; and the closing advice pointed at a control the
  paragraph above it recommends against.
- **A help note contradicted the help card it sits in front of**, telling users
  on the current default that their bright paper was being flattened and to lift
  a ceiling that already sits above anything physical.
- **Layout settings restored from a chart folder are now range-checked**, not
  only checked for the right names, so a hand-edited or damaged `meta.json`
  cannot pass a value the tool refuses.

## v4.1.5-beta.10

**ChromIQ's USB driver installer had never installed a driver. Not for any of
the 28 supported instruments, not on any architecture, not once, and beta 9
shipped it.**

It was found by testing the ArgyllCMS driver path against real hardware for the
first time. Three faults were stacked so that each one hid the next, and a
fourth appeared once they were gone. Beta 9's notes said the driver helper was
proven end to end on real hardware: that was true of the CR30's serial bridge,
and not of the USB half, which is what this release repairs.

This beta also carries the scanner-window and white-point work that landed after
beta 9 was tagged.

### Fixed

- **Windows: the USB driver installer never installed a driver.** Four faults,
  each hiding the next. A ghost registry entry, left by the same instrument on a
  different USB port, still had a driver recorded against it, so ChromIQ
  believed the instrument was ready and never offered to install anything. The
  installer passed `--driver WinUSB`, which is not a wdi-simple option, so
  wdi-simple printed its usage text and exited 0, and ChromIQ read that zero as
  success: it reported an installed driver every time, having installed nothing.
  No destination was given, so the driver was extracted to wherever the elevated
  process happened to start.
- **Windows: ArgyllCMS cannot use WinUSB, and ChromIQ told users to choose it in
  seven places.** An instrument bound to WinUSB is invisible to ArgyllCMS. The
  helper installs libusb-win32 now, and the Zadig instructions no longer point
  users at the one driver that cannot work. If you followed the old advice, the
  helper puts it right: rebinding was tested on an X-Rite i1Studio, from
  `** No ports found **` back to a working instrument.
- **Windows: an install that had not finished was reported as one that failed.**
  If ChromIQ stopped watching before Windows was done, it said the install had
  failed or been cancelled. Nothing had been cancelled and nothing undone, and
  the install was very likely still running. An instrument that was never tried
  is no longer reported as one that failed either.
- **Windows: a chart restored from a Mac was invisible, and a different one was
  used in its place.** macOS and Windows store accented and umlauted filenames
  differently, and NTFS keeps the two spellings apart where APFS folds them
  together.
- **Three controls in the scanner window opened past the bottom of the screen**
  on shorter displays.
- **The scanner white-point default clipped every original brighter than the
  chart's own board.** New scanner profiles start from a better default.
- **The white-point help said "1.00 makes no change".** It is the opposite.
- **Nothing in ChromIQ said that a scanner profile used as an instrument must be
  built for that purpose.** It does now.
- **The seed box read 0** while the chart on screen had been built with
  something else.
- **The consent button was English in eleven languages**, and German had been
  quietly leaking untranslated sentences.

### Changed

- **The driver install now says what it changes before you click.** Installing
  the driver also puts a certificate into two of Windows' trust stores, and it
  stays there after the driver is gone. A button opens the full notice. This
  cannot be avoided: the driver is built for your instrument at the moment it is
  installed, so it has to be signed then too, and ArgyllCMS's own installer does
  the same thing. The notice says what was measured and what was not, rather
  than implying more.
- **The bundled CMYK profile is no longer Adobe's.** ChromIQ was redistributing
  `USWebCoatedSWOP.icc`, which Adobe's licence does not permit us to
  redistribute. It is replaced by ArgyllCMS's public-domain equivalent, and
  `THIRD-PARTY-NOTICES.md` now states the terms for everything ChromIQ ships.
- **The bundled scanner targets are marked AGPLv3**, matching ArgyllCMS, whose
  patch geometry they carry. Measured per file rather than assumed. No
  recognition file changed, and ChromIQ itself remains GPLv3.

## v4.1.5-beta.9

**Windows can now get the driver its instrument needs without leaving ChromIQ,
a colorimeter stopped refusing the most saturated patches on glossy paper, and
a measurement report that failed to save no longer looks exactly like one that
worked.**

Twenty-eight changes, from three directions at once: a Windows machine that
built and hardware-tested the driver helper, a beta tester's review of beta 8,
and a bug reported on a public forum that turned out to be ours.

### New

- **Windows: one place to get an instrument driver.** For ArgyllCMS's supported
  devices and for the CR30's USB bridge. ChromIQ checks what is bound, offers
  the right package, asks for consent before anything elevated happens, and
  says what it did. Proven end to end on real hardware: from a driverless
  device to a working COM port, with the instrument identifying in 92 ms.

### Fixed

- **A CR30 refused the most saturated patches on glossy and satin paper, and
  blamed the instrument.** A guard rejected any reading with three consecutive
  bands at exactly zero, on the premise that "a real dark patch reads a few
  percent, never exactly 0.0". The instrument's firmware clamps, so real ink
  does read exactly 0.0 — and glossy paper crosses that floor where matte never
  does, which is exactly the pattern the reporter described. It refused a vivid
  mid-tone green, and it stopped the session for good: five retries, and
  resuming met the same wall, so the chart could never be finished. Reproduced
  on our own instrument afterwards — three of five ordinary chart patches
  contain exact zeros, and two more sat one band from refusal.
  **Reported by nertog, whose diagnosis was right.**
- **A measurement report that could not be saved said nothing at all**, while a
  report that saved announced itself — so the failure looked identical to
  success. It now says so, and says first that the measurement itself is safe.
- **Saved measurement reports were re-graded by whatever the thresholds say
  today.** A report is a record of a judgement made on a day; it now keeps the
  thresholds it was judged with and the verdict it was given.
- **The file dialog's back, forward and up arrows were invisible in Neutral** —
  measured at 1.03:1 against the toolbar behind them, now 14.69:1. Light and
  Dark improve as well.
- **A test worker died with no traceback and no log**, which made every gate on
  Windows unreadable. A test ended with a thread still running; Qt aborts the
  process for that, and on Windows the abort defeats the crash handler.
- **Fourteen German sentences named buttons that do not exist**, including all
  three buttons of the window that decides whether your measurement is kept.
- **Four languages could not say where a measurement was running.** Italian,
  Portuguese, Polish and Russian glued a preposition to a translated label and
  produced ungrammatical text. Each language now supplies the whole sentence.
- **The button that declines an elevated driver install said "OK".** It says
  "Not now".

### Changed

- **The six buttons under the scanner preview wrap to the width available**,
  three to a line where they fit, with Auto align beside Check alignment —
  the action and the check that judges it. Asked for by Knut.
- **The scanner's Profile type control no longer says something nothing
  measured.** Four hundred profile builds on two targets, scored only on
  patches the fit never saw, settled where each type wins: shaper+matrix below
  about a hundred patches, a lookup table above it. The help text says so, and
  points at where you can read your own patch count. The Lab table clips
  anything lighter than the chart's own white, so the XYZ one is marked as the
  recommended lookup table.

### For developers

- The register in `docs/beta8_open_items.md` now refuses duplicate item ids, a
  fix called FIXED that names a test which does not exist, and a deferred item
  with nobody's name against it.

## v4.1.5-beta.8

**Auto align worked on 8 of the 25 bundled scanner targets. It now works on all
25 — and the reason it failed was in files we ship, not in the recogniser.**

Knut reported that auto align did not work on his charts. Basti then found it
did not work on the test file ChromIQ ships with the app. Chasing that one
report opened the whole scanner path, and most of this release comes out of it:
an under-exposed scan that quietly built a bad profile and then rated it best,
a hand-held scan tilted ten degrees accepted as correctly placed, and a
diagnostic image that drew no outline, so a correct read looked wrong. Several
of these had been shipping for months.

### Fixed — the scanner path

- **Auto align could never work on a bought target.** Every bundled `.cht`
  carried an absolute edge length in a column that ArgyllCMS reads as *strength
  relative to the strongest feature*, where the strongest must be 1.0 — 385.125
  in one file, 3600.0 in another. `scanin` scored every candidate rotation as
  `nan` and refused the match before looking at the picture. Normalised in
  place; the geometry Knut supplied is untouched. **8 of 25 targets aligned
  before, 25 of 25 now.**
- **An under-exposed scan built a profile with no warning, and the app rated it
  best.** The scan is now judged before it is trusted, and a scan too dark to
  profile from says so instead of producing a plausible, wrong profile.
- **A ten-degree hand-held tilt was accepted as a correct placement.** Keystone
  is now measured against a limit rather than assumed away: 328 correct
  placements separate cleanly from 106 wrong ones.
- **Auto align found the right answer and threw it away.** An accepted result
  was extrapolated to the fiducials a second time, moving it back off the
  patches.
- **Auto align and "Fit to the patches" are one button.** Measured over 290
  cells: neither was a subset of the other — 139 cases only the search
  recovered, 30 only the reshaping did, and "Fit" applied a placement that was
  still wrong in 41 of the 118 cases it acted on. Auto align now searches,
  reshapes, and only then submits the result to both picture checks and the
  reference agreement. **68 % → 84 % of placements land on the patches, and
  nothing wrong is applied.**
- **The alignment diagnostic drew no outline**, so a correct read looked
  misaligned; zooming it interpolated away the very edges being judged; and a
  refusal could not be diagnosed from the log. All three now say what happened.
- **A scan that is not the target you chose, an unreadable reference, and a
  scanin diagnostic image loaded as a scan** each said nothing, or blamed the
  wrong thing. Each now names what it found.
- **The profile self-check had no floor and no NaN guard.**

### Fixed — elsewhere

- **A project whose name ends in an underscore and digits silently lost its
  exports.**
- **The ICC filename and the description embedded inside it disagreed** when no
  description was given.
- **"Build anyway" was drawn as "uild anywa"** — three windows built their own
  buttons and never called the helper that has fitted them since #130.
- **Four instruction labels were painted in the one colour that cannot carry a
  word**: 1.25:1 in Light, 1.02:1 in Dark, against the 4.5:1 that AA asks for.
  Now 13.6:1, 5.1:1 and 12.1:1.
- **A self-capturing lambda on the pop-out window's `finished` signal** — the
  same shape that crashed the app through the scroll-bar fade and is now
  guarded there. Replaced with a bound method.

### Changed

- **Every warning, information and question sign in the app is ChromIQ's own.**
  The platform's signs were still showing in 70 places across 13 files. All
  three signs are drawn for Light, Dark and Neutral, and Neutral stays hueless.
- **Explanation has left the Create Chart sections for the ⓘ it belongs to.**
  Four blocks of standing text that sat inside sections now ride on the
  information icon of the control they describe, with the first line also in the
  hover tooltip so an icon carrying something says so without being clicked.
  **246 px of vertical space returned in English, 262 in German**, and the panel
  did not get wider in any of the thirteen languages.
- **The six buttons under the scanner preview read in three rows instead of
  four**, grouped by what each one acts on. The preview itself now takes the
  space the window gives it — it was pinned to its 460 px minimum however large
  the window grew, handing the rest to an empty spacer.

### For developers

- **The 34-check scanner-window sweep lives in the repository**, runs as
  `./run-sweep.sh`, and drives the real window end to end rather than a harness.
- **`docs/beta8_open_items.md` is a register the test suite enforces.** A fix
  called FIXED must name a test that exists; a deferred item must name who
  decided it and why; and the release gate refuses to go green while anything
  marked as blocking release is still open.

## v4.1.5-beta.7

**A third appearance called Neutral, a project with an umlaut that survives the
trip to Windows, and a long night of adversarial testing that found faults
which had been shipping for months.**

Two full review rounds and more than twenty attacking passes went at this
build, each one going at the round before it. Several of the worst things below
were introduced during that work and caught within the hour; they are listed
anyway, because a fault you never saw is still a fault that existed.

### New

- **Neutral, a third appearance.** A designed greyscale scheme, not Light with
  the colour turned down: one accent value, five-cell rules where the tab hues
  used to be, and every icon redrawn to read without colour. Choose it in
  Preferences beside Light and Dark. Light and Dark are byte-identical to
  beta 6 - checked view by view, not window by window.
- **Read single patches works with a CR30**, over USB and over Bluetooth,
  through ChromIQ's own driver. ArgyllCMS has never supported that instrument
  and no fork of it was needed. Pick your instrument in the window, or leave it
  on Detect automatically. Your ColorMunki and every other ArgyllCMS instrument
  behave exactly as before.
- **The scanner and camera profiling window is two panels.** The preview and
  its controls moved to the right, so the twelve wheel-turns of scrolling it
  used to take to reach the last control are now none. It fits a 1280 screen in
  all twelve languages.
- **Auto align, in the scanner and camera window.** Press it and ChromIQ tries
  to place the grid on the chart's patches for you, turning it the right way up
  if the scan was made sideways. It is an addition, not a replacement: nothing
  runs until you press it, one press puts your corners back exactly, and when
  it is not confident it says so and moves nothing rather than guessing. On
  scans it placed the grid correctly in 21 of 29 deliberately awkward cases and
  refused the other 8 out loud. On photographs it is much weaker: it refused
  most of them, and dragging the corners roughly around the chart first is what
  makes it work on a cluttered desk.
- **A profile keeps its accented name.** A profile called Müller-Prüfdruck used
  to arrive as M?ller-Pr?fdruck in Windows' colour management, because the ICC
  field ArgyllCMS fills cannot hold an accent. ChromIQ now writes the name into
  the field that can, and ChromIQ's own Profile Info window reads it back.

### Changed

- **An unmeasured calibration chart is treated as an experiment.** Replace one
  and it is not kept, the way a profile run's chart is not kept. A calibration
  that *has* been measured is always archived to the project's "cal/old"
  folder, and the window now says which of the two is about to happen. Before
  this, the window promised to keep a chart and then deleted five files.
- **The scanner window checks that what it read is the chart you meant.** It
  compares the reference against the chart, the read against the reference, and
  looks for clipping, before it builds anything.
- **Return no longer presses the button that discards a chart.**

### Fixed

- **Windows: a project name that was accepted and then could not be written.**
  Names of about 111 to 120 characters passed the name box and then failed when
  ChromIQ wrote the chart, because Windows limits the whole path rather than
  each folder name. The limit is now worked out from the longest file ChromIQ
  actually creates, and a project you already have opens whatever it is called.
- **Windows: the scanner and camera window would not fit a 1080p laptop.** Its
  smallest height was taller than the screen leaves once the taskbar and title
  bar are taken off, in every language.
- **Two projects whose names differ only in capitals no longer overwrite each
  other's chart.** ChromIQ kept the name you typed while the folder kept its
  own, so one run could hold two charts, each invisible to the other.
- **A measurement is no longer lost when you quit.** Closing ChromIQ during a
  measurement killed the reader, and the reader only writes its file on a clean
  exit, so the reading was gone with no warning. Quitting now asks, the way
  every other way out of a session already did.
- **"Save and stop" saves.** It was sending the reader a key it rejects, so the
  session never ended and nothing was written. "Keep measuring" now keeps
  measuring instead of stranding the session.
- **A single corrupt byte in a measurement no longer destroys it.** One zeroed
  byte in a `.ti3` made ChromIQ read the whole file as a different encoding and
  replace it with nonsense.
- **A project with an umlaut can be opened after a trip through a backup
  drive.** Older Mac disks store accented names differently, and ChromIQ found
  none of the project's files afterwards while telling you the chart was
  missing.
- **A bracket in a project's folder name no longer hides its chart**, and an
  asterisk no longer lets one project claim another's files.
- **A print that never happened is no longer recorded as one.** A sleeping
  printer or a cancelled dialog left a record saying the sheet had been printed
  through the profile, which then silently changed the yardstick every dE in
  the report was measured against.
- **Importing a measurement into a new project asks for the name once.** It
  used to ask twice, throw the first answer away, and leave ChromIQ saying you
  had no project open.
- **The app no longer crashes when a tool window is opened** after a spot read
  ends badly. A scroll bar was also crashing the app outright in some windows.
- **Everything ChromIQ writes now names its encoding**, so a file written on
  Windows and read on a Mac, or the reverse, arrives as what was written.
  This is GitHub issue #178.

### Known issues

- **Auto align has not been tried on a real printed chart.** Every scan it was
  measured against was generated. It is also untested on hexagonal charts, and
  it refuses small targets such as the QPcard, where it cannot reach the
  confidence it requires before moving anything.
- **Windows has now been tried, once, and the test suite could not finish
  there.** The app itself started and worked, in German at 200 % scaling, as a
  source checkout and as a packaged build. The suite hit a crash while drawing
  a checkbox and the run then hung; the hang is fixed and the drawing was
  rewritten, but nobody has yet seen a completed Windows run. Linux is
  untried.
 The encoding
  work above is the fix for a Windows-only fault, and it was written and tested
  on a Mac. If you have a Windows machine, that is the single most useful thing
  you can test.
- **The scanner window's "Correct perspective" tick has no effect** on a normal
  read. Found while testing something else, left alone rather than changed
  under a release.
- Generating a new chart over a run that holds a chart and no measurement still
  replaces it without asking. Unchanged from beta 6, and deliberately deferred.
- In Neutral, a suspect patch is still marked in red. The colour is the
  information there, so it was left rather than flattened.
- Nine controls in the Check and Refine gamut panel cannot be reached at the
  smallest window size. Present in beta 6 as well.

## v4.1.5-beta.6

**Check & Refine now asks where a measurement should go instead of deciding for
you, and four ways to lose a measurement are gone.**

Three rounds of adversarial testing went at this build, each one attacking the
round before it. Most of what follows was found that way, and several of the
faults had shipped for months without anyone meeting them.

### New

- **Check & Refine is a proper import door.** Browse for a `.ti3` that is not
  in one of your projects and ChromIQ asks where it belongs, in the same window
  Build Profile uses, in Check & Refine's own colour. It used to create a
  project without asking.
- **"Just check it where it is."** A third answer, for a measurement you want
  to look at without filing anything: nothing is copied, no project is made,
  and the report is written next to the file itself. The window says plainly
  what that costs you: no run, and nothing to look it up in later.
- **The ColorMunki's dial is drawn.** Both calibration windows now show the
  wheel turned to the mark that window is asking for: the white bar at half
  past four on the gear when it wants calibrating, at six o'clock on the target
  mark when it wants measuring. Every other instrument's windows are unchanged.

### Fixed

- **Declining to teach a CR30 its tile no longer closes ChromIQ.** Pressing
  "Not now", which that window invites you to do, ended the app mid
  measurement and took the readings taken so far with it.
- **The optional calibration window no longer closes ChromIQ either**, and its
  "Skip this step" button now does something. Both faults only appear with an
  instrument that offers optional calibration.
- **Importing a measurement can no longer end the app.** Four separate causes:
  a folder ChromIQ cannot write to, a disk that is full, a drive or share that
  has gone away, and a project whose own `project.json` has been damaged. Each
  now says what went wrong and leaves everything as it was.
- **A measurement can no longer be filed into the wrong project.** Picking a
  folder whose name contains something like a space (a Finder duplicate, an
  unzipped hand-off, a Dropbox conflicted copy) used to make an empty project
  of a slightly different name and then complain that it had no chart in it. A
  project that lives behind a symlink, on an external drive or a NAS, could
  take the measurement into whatever project happened to be open instead.
- **"Nothing has been copied" is true again.** Checking a file where it lies
  used to be followed immediately by a window offering to copy it in, and one
  click made a whole project.
- **Cancel means nothing happens.** Answering Cancel to "Where should this
  measurement go?" used to be met by a second, unrelated question about copying
  chart files.
- **A run with no settings of its own opens on your saved defaults.**
  Selecting a run made before 4.1.5, or a run that was created without a
  chart, used to leave the previous run's instrument, paper, layout mode,
  indicator checkboxes, stamp option, Guided settings and gamut options on
  screen, and then store them as that run's own. Choosing "New run" in the run
  bar is unchanged: it still starts from the run you were on, so a new run is
  "like the last one, with one change".
- **Row numbers fit the row they name.** On a tall chart the automatic size was
  taken from the patch width, so the numbers printed over each other into an
  unreadable ladder; they are now capped at the height of a row. They also stay
  inside the "Text distance to edge" limit instead of walking to the paper's
  edge on charts with more than ninety-nine rows.
- **Guided's patch estimate matches the chart it builds.** It promised 368
  patches on a CR30 A4 sheet that holds 345.
- A refused import no longer leaves a run on disk, moves you to a different
  run, or leaves the target bar naming a run that does not exist.
- A new user with no projects yet can now reach "Just check it where it is".
  The window it lives on refused to appear when there was nothing to list.

## v4.1.5-beta.5

**Row numbers can now be printed on any chart, and a preset stops naming your
project after itself.**

Two reports from Knut.

### New

- **"Show row numbers".** ChromIQ has always printed a number beside each row
  of patches on a SpectroScan and a CR30 chart, which — together with the
  letters along the top — lets you find one patch among several hundred the way
  you find a square on a map: strip A, row 12. It was never offered anywhere
  else. There is now a checkbox for it in the layout panel, next to "Show strip
  indicators", for every instrument.
- Every chart you have already made looks exactly as it did. The setting starts
  out as "whatever this instrument normally does", so nothing changes until you
  tick or clear the box yourself. Your choice is then saved with your presets
  and with the chart.
- Switching it on reserves 7.5 mm down the left edge, so there may be room for
  slightly fewer or slightly smaller patches. The estimated patch count takes
  that into account, and so does the chart ChromIQ actually builds.
- Where the clip border would be printed over the numbers, the layout inspector
  says so and offers the two ways round it.

### Changed

- **A preset no longer names your project after itself.** Loading a built-in
  preset with the name box empty used to name the project after the preset, so
  a folder, the name printed on the chart and the finished ICC profile could
  all end up called something like "i1Pro-A4-162p-1page-Portrait-w7.5mm".
  ChromIQ now asks you for a name.
- **The window that asks now takes the answer.** It has a name box, a Continue
  button, and a ⓘ that explains what makes a good name and where that name will
  show up later. Type it and the chart you asked for is built — no going back to
  a field elsewhere and picking the preset a second time.

### Fixed

- Choosing a SpectroScan or a CR30 could silently switch off the row numbers
  those two instruments have always printed.
- A preset chosen while a project was already open could rename that project
  after the preset.
- The name is now settled before ChromIQ checks whether it already belongs to a
  project, so an existing project is never quietly replaced.
- A name too long for the filesystem is refused with an explanation, instead of
  failing halfway through and leaving a half-made project behind.
- The live chart preview no longer opens a window while you drag a slider.

### Known issues

- In "Prioritise chart area", the row numbers still cost 7.5 mm of paper that
  is then left empty at the right-hand edge. This affects SpectroScan and CR30
  charts as well, and predates this release; it is being tracked separately.

## v4.1.5-beta.4

**Finding out why Bluetooth will not connect — and a magnet guard that was
silently switched off for some people.**

### Fixed

- **A tile learned over the USB cable did not protect you over Bluetooth.**
  ChromIQ files your instrument's white-tile value under the instrument's own
  id, and it was reading a different id on each connection — so the magnet
  guard looked under a name with nothing stored against it and stayed off.
  Nothing was ever measured wrongly because of it, but the protection was
  absent on the one connection that has no other defence.
- **A failed Bluetooth connection left nothing in the log.** Success and
  failure looked identical afterwards, which made "did it even try?" an
  unanswerable question.
- **The help-icon debug line was filling your log.** It recorded every help
  icon the app built — around three fifths of everything ChromIQ wrote — and
  pushed the entries that diagnose real faults out of the file. Removing it
  roughly triples how far back your log reaches.

### Changed

- **The Measure tab now says how it connected**, over the cable or over
  Bluetooth, in the session log. ChromIQ chooses for you, and until now it
  never said which it chose.
- **The Bluetooth report says more.** It counts devices that advertise no
  services at all — which is allowed, and means ChromIQ may never have looked
  at your instrument — and it is honest that a serial number you type may not
  match what the instrument broadcasts, so a silent result does not rule your
  instrument out.
- **The Tools menu is capped and scrolls.** It had grown past the bottom of
  smaller screens, where the last tools could not be reached.

### Known issues

- Bluetooth has still only been used successfully on macOS. If it will not
  connect for you, Tools → Instruments → CR30 Bluetooth report is what to send.

## v4.1.5-beta.3

**Aiming help for the CR30, a legend that gets out of your way, and the layout
controls where the help says they are.**

### New

**See where the instrument will sit.** A CR30 is placed on each patch by hand,
and its 33 mm body hides the patch the moment you lower it — so you cannot look
at what you are aiming at while you aim. The preview now draws that body to
scale, dashed, on the patch you are being asked for: line it up on screen, note
which neighbours it covers, and put the instrument down so those same neighbours
are evenly covered. A second, much smaller circle appears only when there is a
problem — the 4 mm measuring opening, shown when the patch is too small for it,
in which case part of every reading is the neighbouring patch. Both figures come
from the manufacturer's own specification. The option is in the Measure tab's
live-preview section and appears for the CR30 only.

**A Bluetooth report, for when the instrument will not connect.** Tools →
Instruments. It looks at what your computer's Bluetooth can see, whether
anything is offering the service a CR30 uses, and whether ChromIQ's own search
accepts it — so the three cases can be told apart instead of guessed at. It
writes a file you can send. Nothing it does can disturb your instrument: it is
never asked to measure and never asked to calibrate.

### Changed

**The legend fades out when you point at it**, so you can see the patches
underneath. It sits in the bottom paper margin, but on a chart whose patches run
to the edge it has to rest on the last row — now it simply gets out of the way.

**Patch size and Patch scale have moved into Basic**, next to "Prioritise patch
size", where the help has always said they were. They were in Expert Options,
collapsed, while the other layout method showed its settings in plain sight.

### Fixed

- **"Prioritise chart area" now honours your left margin.** A 7.5 mm band for
  the row numbers was reserved OUTSIDE it, so a 1 mm margin put the first patch
  at 8.5 mm. The row numbers now sit inside the margin, and the panel warns when
  it is too tight for them.
- **The margin readout says what it measures** — "Left (to first patch)" — and
  explains the two things that legitimately sit in that space.
- **A flagged patch keeps its whole red ring.** On a hexagonal chart the
  neighbouring patch was painted over part of it.
- **Loading a new chart no longer shows the previous chart's measurements.**
- **The legend no longer lands at the top of the sheet**, over the column
  letters, on charts whose strip geometry is not recorded.

### Known issues

- Over Bluetooth the learning step asks for TWO presses with the cap on, not
  one, and does not yet say so while it waits.
- Bluetooth has still only been used successfully on macOS. If it will not
  connect for you, the new report under Tools → Instruments is what to send.

## v4.1.5-beta.2

**The magnet guard now works on your instrument, not only on the one it was
built from — and you can take a reading with the space bar.**

A magnet at the CR30's measuring opening stops it measuring: it takes a white
calibration instead and hands back its stored white-tile value. That value looks
like a perfectly ordinary patch colour, so the only defence is recognising it.
Until now ChromIQ recognised ONE instrument's value, hard-coded — and the only
other CR30 anyone has measured reads up to 4.69 %R away, ninety-four times the
tolerance. On anyone else's device the check matched nothing and its owner had
no protection at all.

### New

**ChromIQ learns your instrument's white-tile value.** One press with the cap
on over USB — two over Bluetooth, where the instrument does not report that the
opening was covered and ChromIQ instead requires two identical readings, which
real measurements never are. Offered once after calibrating. That press is harmless to your calibration:
measured across three experiments on real hardware, a capped press does not move
the white reference. The value is filed against your instrument, so a second
CR30 never inherits the first one's — over USB by its serial, over Bluetooth by
its address, which distinguishes two devices on macOS, Windows and Linux alike.

**Space, or Enter, takes the reading** without touching the instrument. That is
not only convenience: pressing the instrument's own button moves it, by about
ten times its own measurement noise — 0.5 %R against 0.05 %R, both measured.
Keeping it still is measurably more accurate. ChromIQ offers the key once it has
learned your instrument's tile and refuses it before then, because a reading
ChromIQ asks for cannot report the magnet gate, and the learned value is what
stands in for it.

**A CR30 chart no longer defaults to printing spacers.** A spacer exists so a
strip reader can find where one patch ends as it is swiped across the row. A
CR30 is lifted onto each patch by hand and never swipes, so a spacer is ink it
cannot use — and the width it costs is patches per sheet. Guided already knew
this; Manual and From Profile Gamut now do too. It is a default, not a rule:
turn them back on and you get them.

### Fixed

- **Bluetooth: the remembered address is identified before anything is written
  to it.** `ffe0` is the generic service every hobby gadget exposes, and the
  next frames sent to whatever answers there are calibration commands.
- **The magnet window no longer prints its own explanation back at you** in
  capitals, labelled as something the instrument said. It did not say it.
- **"With a magnet at the opening the instrument does not measure at all"** was
  the opposite of the danger. It answers — with a plausible number, which is
  the whole reason the guard exists.
- **A reading refused as a repeat** said "bit-identical" and "the low bits", and
  blamed the magnet in a window whose advice was to press the button again.
- **Seven places quoted the "Refine / resume existing measurement (-r)"
  checkbox without its flag** — and Polish quoted a label that did not exist on
  any control.

### Known issues

- Over Bluetooth the instrument reports no serial, so its address is used to
  tell two units apart. If your Bluetooth pairing is reset, ChromIQ offers the
  learning step again rather than trusting a stale value.
- Over Bluetooth the learning step asks for TWO presses with the cap on, not
  one, and it does not yet say so while it waits — if it seems to hang after
  the first press, press again. Over USB one press is enough.
- The keyboard trigger is refused until your instrument's tile is learned. This
  is deliberate — see above — but it means Space does nothing on a fresh
  install until you have been through the one-off step.

## v4.1.5-beta.1

**ChromIQ can now measure a chart with a CR30.** It is the first instrument
ChromIQ drives itself rather than handing to ArgyllCMS.

The CR30 is a low-cost spectrophotometer with no ArgyllCMS support of any kind,
so everything here — finding it, identifying it, calibrating it, reading a patch
— is new. It was reverse engineered on real hardware over several weeks; the
protocol notes, the captures, and the experiments that turned out **wrong**, are
public at https://github.com/itsab1989/chromiq-cr30-research.

**Where it has actually been used:** macOS over USB and over Bluetooth, and
Windows on ARM over USB, each with a real instrument and a real chart. Bluetooth
on Windows and everything on Linux should work and have not been tried on
hardware — please tell us if you get there first.

### Before you start — Windows needs a driver

The CR30 talks through a CH340-class USB-to-serial chip, and Windows needs WCH's
driver for it. macOS needs nothing at all. On Linux the driver is part of the
kernel, so there is nothing to install, but your user needs permission to open
the serial port (on most distributions, being in the `dialout` group).

1. Download **CH341SER** from **wch-ic.com**.
2. Run the installer, then unplug and replug the instrument.
3. On **Windows on ARM** you need version **4.0.2026.02 (11 February 2026) or
   newer** — the older packages do not include ARM64 and will install without
   doing anything.

If ChromIQ says no instrument was found while the CR30 is plugged in, this is
almost certainly why: look in Device Manager for a device with a warning
triangle. The cable and the instrument are fine. We would like ChromIQ to tell
those two apart itself, and it does not yet.

> ⚠ **Do not use Preferences ▸ “Install USB Driver…” for the CR30.** That button
> installs WinUSB, which is right for the colorimeters it lists and wrong here —
> it would replace the serial driver and the instrument would stop being found.
> It does not offer the CR30; please do not point it at one by hand.

The full page is `docs/cr30_platform_support.md`.

### How measuring with a CR30 works

- **ChromIQ calibrates it for you.** A window shows both calibration steps as a
  picture, with the current one marked, so the two cannot be confused. There is
  no button to press on the instrument.
- **The dark reference is offered as a tick-box** on that same window, taken
  against open air — your CR30 has no black tile. It is off unless you ask for
  it, so it never becomes a second window on every measurement. Afterwards
  ChromIQ reads once and tells you what came back — see below for exactly what
  that does and does not prove.
- **ChromIQ cannot check a white calibration at all**, and says so rather than
  implying otherwise. The instrument reports the same value whatever is under
  the cap, so a calibration against the cap's green face looks exactly like a
  good one. Your eyes are the only check there is.
- **Read a patch by pressing the button on the instrument.** ChromIQ highlights
  the patch it is waiting for, and never highlights one it is not listening to.
- **Bluetooth needs no driver on any platform.** A phone app that is merely
  *connected* takes the button press exclusively, so close it before measuring
  or your readings will never arrive.
- **A Bluetooth calibration takes about three seconds.** ChromIQ remembers the
  address it last reached your instrument at, so it does not search for a device
  it has already met. If that address stops working — a different computer, a
  second instrument, a reset Bluetooth stack — it searches again by itself.

### The safety part, which matters more than it sounds

**A magnet at the measuring opening does not measure — it recalibrates.** The
instrument takes a white calibration from whatever it is resting on and returns
a stored constant, and nothing in the reply says so. A laptop lid, a fridge
door, a magnetic desk mat or the instrument's own cap will do it, straight
through a sheet of paper.

ChromIQ detects this, **refuses the reading**, stops the measurement, and offers
to retake the white calibration on the spot. Everything measured before that
moment is safe and already saved. It cannot be prevented — the only signal
arrives inside the reading it has already spoiled — but it is never accepted in
silence.

Over USB this is caught on every unit. Over Bluetooth there is no equivalent
signal, so on a CR30 other than the one this was developed on the first such
reading may not be caught. Use USB if you have the cable.

### Fixed

These affected 4.1.4 and are not about the CR30.

- **On Windows, every measurement lost its own bookkeeping.** ChromIQ's
  measuring engine reports what it is doing as it goes, and a Windows chart path
  like `C:\Users\…` was written into that channel without escaping — so the
  message carrying the strip map and the patch count was thrown away silently,
  on every measurement. macOS and Linux were unaffected, because their paths
  have no backslashes.
- **The Zadig driver instructions now warn CR30 owners.** Those steps say to
  find your instrument and give it the WinUSB driver, which is right for every
  colorimeter ChromIQ lists and wrong for a CR30 — it is reached through a COM
  port, and WinUSB would remove it. ChromIQ also now refuses outright to install
  WinUSB on a USB-serial instrument, whatever asks it to.
- **The driver window counts properly**: “device(s)” and “colorimeter(s)” are
  gone.

### Found by testing it on the bench, not by reading the code

- **The check after a black calibration cannot tell you the reference was taken
  against the right thing**, and no longer implies it can. A dark calibration
  *defines* what zero means, so whatever the instrument was pointed at becomes
  the new zero and reads as nothing a moment later — calibrated deliberately
  against white paper on a real CR30, it read back 0.004 %. What it still gives
  you is the number itself, recorded where you and we can both see it. Getting
  that step right is your eyes, not ours, and both windows now say so.
- **Every calibration message used to be erased.** ChromIQ cleared the
  measurement log after the calibration had already written to it, so the
  read-back result, the note that a white calibration cannot be verified, and
  the note about skipping the dark step were all wiped a moment after they
  appeared. Nobody had ever read any of them. The reading now also goes to the
  log file, so it survives in a problem report.
- **A dark reference that does not look dark now stops and asks**, instead of
  mentioning it in a log panel you may have collapsed. It offers to take the
  calibration again on the spot.
- **When the instrument goes away mid-session, ChromIQ says so in plain
  words** — it used to pass on the Bluetooth library's own sentence, "Service
  Discovery has not been performed yet" — and it no longer tells you the
  measurement can go ahead over a connection that is gone.

### Known limits

- The measurement preview's legend can cover the last row of patches when the
  page margin is small.
- Help cards still print with US Letter measurements on Letter paper.
- On Windows, “no instrument found” is also what you see when the driver is
  missing. The two should be told apart and are not yet.

## v4.1.4

Every "Save as…" dialog in 4.1.3 was broken. One line was at fault, nothing had
ever tested it, and it took a bug report about a help card to find it. Looking
for its neighbours turned up more: typing `0.7` into a number field gave you
`7.0`, a chart build you interrupted destroyed the chart it was replacing, and
deleting a project could destroy half of it and then tell you nothing had
happened.

### Fixed

- **Every “Save as…” dialog works again.** The help card's PDF, the profile
  report, the measurement report, the spot readings, the clip template, the
  layout-preset export, the soft-proof image, the patch colours, the i1Profiler
  export — twelve in all. The shared save dialog overwrote its own *parent
  window* argument with a folder path, so it raised an error before it could
  open, for every caller that suggests a file name. Reported against Help ▸
  SAVE AS PDF…, where it showed as “Something went wrong while writing the PDF”.
- **Typing `0.7` no longer gives you `7.0`.** On any computer set to a language
  that writes decimals with a comma — German, French, Spanish, most of Europe —
  every number field rejected the `.` you typed, closed up the digits, and left
  a number ten times too big, in range, with nothing on screen disagreeing with
  it. All fourteen fields. The one that costs the most is the patch-consistency
  tolerance under Measure: ChromIQ really sent `chartread -T7.00` instead of
  `-T0.70`, which tells the instrument to accept a strip ten times further out
  of agreement than you asked for — a measurement that looks fine and is not.
  Both `.` and `,` are now read as the decimal point, whichever your computer
  uses.
- **A chart build you stop, or that fails, no longer destroys the chart it was
  replacing.** The old chart is set aside before the build starts and put back
  on any ending that does not produce a new one — including closing ChromIQ
  while it runs. This matters most in the window the app itself tells you to
  spend waiting: between printing a chart and measuring it. Losing the chart's
  `.ti2` there makes the sheets on your desk unreadable, and because the layout
  seed lives only in that file, building again from the same settings produces
  a different chart that no longer matches them.
- **There is a Stop button on Create Chart.** Until now the only way out of a
  build was to quit ChromIQ, which was exactly what destroyed the chart.
- **Cancelling a name prompt no longer closes ChromIQ.** Loading a patch set
  with no project open, or copying in a profile that lives outside your working
  folder, asks you to name the project — and pressing Cancel there shut the app
  down instead of simply stopping. It has done that in every version since
  4.0.0.
- **A help card PDF that cannot be written no longer reports success.** ChromIQ
  asked the PDF tool whether it had complained; the tool does not complain, it
  simply paints nothing. The file itself is checked now, and an empty one is
  removed rather than left behind under the name you chose.
- **Typing the project name is no longer sluggish.** One keystroke in the
  Create Chart name field recomputed the whole page layout — a column-fit search
  measuring all 26 capital letters, over 51,000 text measurements per key
  pressed, to answer a question whose answer never changes. Measured at 82 ms a
  keystroke; now about 4 ms. The same saving applies to every layout estimate
  and to building a chart.

### New

- **ChromIQ tells you when a project of that name already exists.** Type a name
  you have used before and a line appears under the box; build, and a window
  names the folder, lists what each of its runs holds, and lets you choose:
  carry on in a run you pick (a new one by default, which costs nothing),
  replace the project after a second confirmation, use a different name, or
  stop. Before this, ChromIQ opened that project in silence and built into it.
- **You choose which run to continue in**, in that same window, instead of the
  project's own last run being taken for you.
- **Backing out of a built-in preset now really changes nothing.** Pick one from
  the ★ list, read the window, press Cancel, and ChromIQ used to leave you in
  Manual with the preset's whole layout in the panel — and quietly kept four of
  its choices as your app-wide settings, including whether the ChromIQ layout
  engine is on and how the ruler marks are drawn. Everything goes back now: the
  mode, every setting on the page, the layout, the name field, any section you
  had opened, and the preset list itself, which returns to the preset you
  actually had and can be used to choose that one again. Triple Density in
  particular used to come back ticked but dead: the layout it hides was gone, so
  unticking it afterwards changed nothing.

### Fixed — your work is safer than it was

- **Deleting moves things to your Trash** — the Recycle Bin on Windows, the
  Wastebasket on Linux — so you can bring them back until you empty it. It used
  to remove files one by one and stop at the first it could not: one read-only
  sub-folder was enough to destroy ten files of twenty-nine, `project.json`
  among them, so ChromIQ could no longer open what was left — while the window
  said “Nothing was changed.” A move to the Trash cannot half-happen, and when
  there is nowhere to put the files nothing is touched at all.
- **The Delete window stops claiming nothing will be lost when something will.**
  Re-making a chart on a measured run archives the measurement and the profile
  into the run's “old” folder, on purpose, because they cannot be recreated.
  Delete only looked at the live files, so such a run reported itself as never
  measured — and the window said so while deleting two archived measurements, a
  profile and both averaging readings. It now counts what is in “old”, names the
  dates, and mentions the copy of the chart your measurement was taken with.

- **The individual readings of an averaged measurement are no longer deleted.**
  Re-generating a chart archived the measurement and the profile and then
  removed `reads/read1.ti3`, `read2.ti3`… — instrument readings taken by hand,
  which nothing can bring back. They are archived with everything else now.
- **Projects in a sub-folder of your ChromIQ folder are proper projects.**
  Renaming one used to fail and leave an empty project at the new name while
  abandoning the real one; the “this profile has already been built” guard could
  not see its profile; and “Delete the whole project” refused and said nothing.
- **Replacing a project is all or nothing.** It could fail half way and leave
  the folder neither the old project nor a new one, while reporting that nothing
  had changed. Everything is put back now, and a failure is a window rather than
  a line in the log.
- **A project folder with an unreadable or hand-edited `project.json` can no
  longer crash Generate Chart**, or steer ChromIQ outside the project folder.
- **The clip-template export lists your files again.** The dialog was handed a
  label where it expected a file filter, so it filtered on the words in it.
- **Your log is readable.** Nine minutes of use produced 2,315 lines, of which
  1,813 were the image library talking to itself and 101 were ChromIQ. The noisy
  libraries are quiet now, so a real fault is not pushed out of a rotated log by
  chatter — and ChromIQ says plainly whether it opened an existing project or
  created a new one.

### Also

- The website's Create Chart, Measure and scanner sections were rewritten, and
  two sections added: keeping a profile honest over months, and where your work
  lives.

## v4.1.3

ChromIQ now speaks thirteen languages properly, not just completely — every
catalogue was read end to end and the words on one screen were made to agree.
Thirty-eight new i1Pro charts, printable help cards, and a long list of things
that quietly did the wrong thing.

### New

- **Thirty-eight new i1Pro charts.** Nineteen with 7.5 mm patches in A4, US
  Letter and A3, and nineteen with 8 mm patches, from 156 up to 4,212 patches.
- **Help cards can be printed.** A Print… button on any open card, laid out for
  the paper rather than the screen, with the ChromIQ wordmark and the spectrum
  band on every page.
- **Three more help cards** — one each for the tools that had none: designing a
  patch set, reading single patches, and the patch cube.
- **A Close Project button**, third along the top left, beside Open Chart File.
- **Keyboard shortcuts appear in tooltips**, spelled the way your own keyboard
  spells them — ⌘1 on a Mac, Ctrl+1 everywhere else.

### Changed

- **All thirteen languages were swept for consistency, one at a time.** The same
  control was often named several different ways in one language — and the
  second name usually already meant something else. Italian used one word for
  both *chart* and *paper*, so the scanner help said "clean the glass and the
  paper" when it meant the chart. Polish used its word for *tab* to mean
  *chart*. Portuguese used one word for *gamut*, *gamma* and *range*. Russian,
  Norwegian and Chinese each carried five names for one thing. Around 2,900
  entries were corrected.
- **French now addresses you informally**, matching German, Dutch, Italian and
  Spanish — it had been split down the middle, saying "vous" in a help text and
  "tu" in the tooltip beside it. **Portuguese is consistently European
  Portuguese**, including the update notice everybody sees.
- **Preferences opens in about 0.7 seconds instead of 2.3.**
- **The Red River presets are Knut's own again**, and the i1Pro preset list is
  ordered by paper, then patch count, then page number.

### Fixed

- **A project name containing a dot split its files in half**, and the project
  could not be measured. 120 of the 130 built-in presets suggest such a name.
  Projects already broken this way are repaired when you open them, and nothing
  is deleted — the old files are kept.
- **Guided mode used ArgyllCMS printtarg instead of ChromIQ's own layout
  engine** whenever "Print info in left clip area" was ticked — a setting
  written only by the Manual tab, which Guided has no control for. So a box
  ticked in one tab changed what another tab produced, invisibly, while the
  screen still said "ChromIQ layout engine".
- **Your chart was re-drawn and overwritten when you had not asked for it.**
  With auto-update preview on, changing module, picking a different run, loading
  a preset, pressing Reset or opening a chart file each silently re-laid out the
  chart and rewrote it to disk.
- **The Create Chart ▸ Manual panel was cut off on the right in nine of the
  thirteen languages** — controls under the scrollbar, the ⓘ buttons sliced in
  half. Several controls had been sized against the English word they show, so
  German's "automatisch" arrived as "natisch".
- **The margin check no longer accuses a chart of breaking its own margins.** 45
  of the built-in charts are drawn at 200 dpi and land exactly on their declared
  margin, but were reported inside it because a chart's edges can only fall on
  whole pixels.
- **Duplicating a run dropped 17 of the 27 things it records**, including every
  Create Chart setting.
- **ChromIQ could create a project you never asked for** — three separate ways,
  including simply opening the Tools menu.
- **Closing a window could crash ChromIQ.**
- **A wrong ArgyllCMS path could lock you out of the app.**
- **Help text named buttons that do not exist** — twenty of them, including a
  tick box removed in 2025 and advice the app itself warns against. Corrected in
  English and in every language.
- **Printed help cards came out at a third of their size on macOS**, lost whole
  pages of text silently, and printed sheets with nothing on them.
- **ChromIQ left large temporary files behind** after soft-proofing.
- **Print Chart's settings were lost when you closed the project**, and settings
  could follow you from one run into another.

### Known issues

- A chart built in Guided and then continued in Manual is judged against layout
  defaults rather than your instrument's minimums, so it can show a green
  "Margins: OK" on a sheet the instrument cannot read. Judge margins from the
  Guided panel. See issue #171.

## v4.1.3-beta.21

Every language got read end to end, and the panel that had been quietly cut off
in nine of them now fits.

### Fixed

- **The Create Chart ▸ Manual panel was cut off on the right in nine of the
  thirteen languages.** Controls ran under the scrollbar, the ⓘ buttons down the
  right edge were sliced in half, and the panel could be swiped sideways. The
  worst was the row of preset buttons — in German, "Auf Vorgabe zurücksetzen /
  Vorgabe aktualisieren / Vorgaben bearbeiten" needed 60 px more than the panel
  has, Swedish 155 px more. Those buttons now wrap onto a second line instead of
  pushing everything sideways, so all three labels are readable in full.
  English is unchanged.
- **Several controls were sized against the English word they show.** The
  patch-size boxes reserved room for "auto" and cut German's "automatisch" to
  "natisch"; the "Stamp settings used on the chart" tick box lost its last
  letters behind its ⓘ; three tick boxes in the margin panel and a Portuguese
  label ("mático") were clipped the same way. Each now measures the word it
  actually shows.
- **The Measure tab scrolled sideways in Spanish, Portuguese and French** — a
  dropdown pinned to an English width.

### Changed

- **All thirteen languages were swept for consistency, one at a time.** The
  same control was often named several different ways in one language — and
  sometimes the second name already meant something else. Italian used one word
  for both *chart* and *paper*, so the scanner help said "clean the glass and
  the paper" when it meant the chart. Polish used its word for *tab* to mean
  *chart*, colliding with itself in a single sentence. Portuguese used one word
  for *gamut*, *gamma* and *range*. Russian, Norwegian and Chinese each had
  five names for one thing. Around 2,900 entries were corrected in total.
- **French now addresses you informally**, matching German, Dutch, Italian,
  Spanish and the others — it had been split down the middle, saying "vous" in
  a help text and "tu" in the tooltip beside it.
- **Portuguese is consistently European Portuguese**, including the update
  notice everybody sees.
- **Help text no longer names buttons that do not exist.** Twenty English
  strings pointed at controls that had been renamed or removed — one described
  a tick box deleted in 2025, and another gave advice the app itself warns
  against. All corrected, in every language.

## v4.1.3-beta.20

Changing tab, picking a run or loading a preset re-drew your chart and wrote it
to disk. And the help cards named eleven buttons that do not exist.

### Fixed

- **Your chart was re-drawn and overwritten when you had not asked for it.**
  With "Auto-update preview" on, generating a chart in Guided and then clicking
  MANUAL replaced the sheet you had just made — 450 ms after the click, with
  nothing touched. It happened again when you merely selected a different run in
  the run bar, when you loaded one of your own presets, when you pressed Manual's
  "Reset", and when you opened a chart file with Open Chart File (.ti2). Filling
  the layout boxes on your behalf looked exactly like you turning a knob, so the
  live preview believed the layout had changed. It now settles at the end of each
  of those operations; a change **you** make still refreshes the preview at once.
- **Eleven help-card steps named buttons that do not exist.** Six described a
  "Disable bidirectional reading" tickbox that was removed from ChromIQ in 2025 —
  the real control is the Measure tab's "Strip recognition" row with its "Auto"
  box. Seven said "Analyse" where the button reads "Analyse Profile Quality", two
  said "Load .ti3" where there is an icon and a folder button, and others named
  "Use as Pre-conditioning Profile", "Read again & average" and "Empty the run".
  All corrected in English and in all twelve languages.
- **A help card advised something the app itself warns against.** The new
  strip-recognition text told you to switch off "Auto" and force bidirectional
  reading if you scan in one continuous motion. On a fixed-order chart that can
  latch onto the wrong strip and quietly build a profile with colour casts —
  which is why ChromIQ shows a warning when you do it. The cards now say to leave
  "Auto" ticked and let ChromIQ choose.
- **A help card said "Auto" picks the strip-recognition mode from your chart
  and your instrument.** It reads the instrument alone — so on an i1Pro with a
  fixed-order chart it chooses bidirectional reading, which is the case ChromIQ
  separately warns you about. The card now says what Auto really does.
- **The margin warning named the wrong minimum in every language but English.**
  When a margin came out short, the panel had to say whether it missed your
  instrument's minimum or the one the chart itself was laid out to. It decided
  by inspecting a translated sentence, so outside English it always said
  "instrument" — quoting a figure no instrument setting carries.
- **"Check && Refine" appeared with two ampersands** in three help texts.
- **A US Letter help card printed a sheet with nothing on it** — the
  "Your first profile" card, after its text grew.

### Changed

- **The margin check no longer tightens itself on a coarse chart.** beta.19
  capped the allowance at one pixel of 200 dpi; that made correct charts accuse
  themselves. A factory preset changed only from 200 to 180 dpi reported "Top
  margin 33.9 mm is below the 34 mm minimum" against a layout that sits exactly
  on its box. A chart cannot be measured more finely than the pixels it is drawn
  on.
- **The "room left on the last page" hint no longer contradicts itself.** On a
  Guided chart it read "space for about 22 more patches on it (the page holds
  about 0 in total)". Both numbers came from re-deriving a page the recipe cannot
  describe, so the hint is now left out for those charts rather than guessed at.

### Under the hood

- One design specification, `per_target_settings.md` §7 B, prescribed a guard
  that cannot work — the handler it governs fills the panel twice and the second
  fill runs after the guard is down. Rewritten to describe the shape that holds,
  marked as awaiting confirmation.
- Three tests that could not fail were removed or repointed: a function nothing
  called, and the run-switch test the specification says nothing ships without,
  which had been passing against a stand-in class with no timer.

## v4.1.3-beta.19

Guided mode has been quietly using the wrong layout engine since June, and the
twelve translation catalogues are complete.

### Fixed

- **Guided mode used ArgyllCMS printtarg instead of ChromIQ's own layout
  engine** whenever "Print info in left clip area" was ticked. That setting is
  written only by the Create Chart ▸ Manual tab's "Save as defaults" button, and
  Guided has no control for it — so ticking a box in one tab permanently changed
  what another tab produced, invisibly. Meanwhile the Guided screen said
  "ChromIQ layout engine" and predicted the engine's patch count, so the number
  on screen could differ from the chart that was built. Present since
  2026-06-30, in the very change that was supposed to make Guided engine-only.
  **If you had that box ticked, your charts will now look different** — see
  below.
- **The chart preview told you to press a button that could not help.** A
  freshly made Guided chart showed red marker dashes captioned "Markers not on
  this sheet yet — press Generate Chart", but the marker settings live only in
  Manual, and Guided charts never carry markers — so pressing Generate Chart
  rebuilt the same sheet and the message came back. Guided now shows what the
  sheet actually carries, and never claims a change is pending.
- **The margin check no longer accuses a chart of breaking its own margins.**
  45 of the built-in charts are drawn at 200 dpi and land exactly on their
  declared margin, but were reported 0.05 mm inside it because a chart's edges
  can only fall on whole pixels. The check now allows one pixel — the smallest
  error a printer can actually make — instead of a fixed figure that happened to
  suit 300 dpi.
- **A built-in chart preset could build the wrong chart.** After choosing
  Presets ▸ Default, picking the same built-in preset again produced a chart
  with 6 strips instead of 7, no clip band, no ruler marks and none of the
  preset's margins.

### Changed

- **All twelve languages are complete** — every text ChromIQ shows is now
  translated in German, Dutch, Spanish, French, Italian, Portuguese, Swedish,
  Norwegian, Polish, Russian, Japanese and Simplified Chinese.

### If you had "Print info in left clip area" ticked

Your Guided charts were being laid out by printtarg and will now be laid out by
ChromIQ's engine. For i1Pro on A4, US Letter and Legal nothing changes — 484
patches, 22 strips, as before. A4R gains 16 patches, US Letter rotated gains 17,
and A3, 11x17 and A2 gain a whole extra strip. Every affected sheet looks
different. Nothing you have already measured is invalidated: a Guided chart
rebuilt from its own record always produced a different sheet anyway, because
printtarg charts record no layout recipe.

Gate: 7452 passed, 140 skipped, 2 xfailed.


## v4.1.3-beta.18

Fixes found by reviewing what beta.17 actually shipped, plus Knut's beta.17
notes. **Two of these were security or data faults in the repair added one
release earlier.**

### Fixed

- **The project repair could rename files outside the project.** The repair
  added in beta.17 executed its record of planned moves without checking that
  the paths stayed inside the project folder, so a project folder containing a
  crafted or merely corrupted `name-repair.json` — the kind of folder people zip
  and send each other — could rename files anywhere the recipient can write, the
  moment they opened it. The repair now refuses any entry that points outside
  the project, and says so in the log. Proven both ways: the shipped beta.17
  moves the file, this build does not, and a legitimate rename inside the
  project still runs.
- **The repair's undo record could be lost exactly when it was needed.** It was
  written by truncating the file first, so running out of disk part way through
  left an empty record *after* the renames had happened. It is now written to a
  temporary file and swapped in atomically — a move ChromIQ cannot record is a
  move it does not make.
- **One malformed entry no longer disables the repair for that project for
  ever.** A path containing a NUL byte raised an error the repair did not catch.
- **The Red River charts no longer show the “Full layout setup” label** (Knut,
  beta.17). The label means the patch-set editor has the chart's complete
  design; those six ship the page layout but not the colour-set design, so it
  overpromised. 115 of the 130 built-in charts carry it — the six Red River and
  the nine “by Pharmacist” charts do not.
- **The second patch-set warning is gone.** Ticking “Edit patch recipe (override
  preset)” already opens a window saying the loaded patches will be replaced,
  and that box is shown for a patch set you loaded yourself, not only for a
  built-in preset — so a second window at Generate time interrupted a decision
  you had already made (Knut).
- The landing page now says ChromIQ ships **130 ready-made chart presets**, and
  its embedded version metadata no longer claims 4.0.0.

### Also

- Three comments in the source described behaviour the code does not have,
  including one claiming the app tells you when it has repaired a project. It
  does not — for now that is a log line only, and the comment says so.
- An 842 KB stray backup file that a blanket `git add` had committed is removed,
  and that class of file is ignored from now on.

### Known, and deliberately not changed in this build

- A built-in ColorMunki preset warns that its own right margin is 0.055 mm below
  its declared minimum, and only when chosen through the ★ overlay. The printed
  chart is correct and the warning is accurate; the discrepancy is in the layout
  engine, not the check, so widening the check would hide it. Tracked as #167.

Gate: 7431 passed, 140 skipped, 2 xfailed.


## v4.1.3-beta.17

Knut's Red River presets, exactly as he sent them, and the repair for projects
whose files were split by the dotted-name bug.

### Fixed

- **The Red River presets are Knut's own again.** All six were replaced with the
  files he supplied, field for field: the markers-per-patch values he chose (5
  on the i1Pro charts, 7 on the ColorMunki A4 8-page, 3 on the rest), his
  ColorMunki margins, the clip band on the right with flip 180° for ColorMunki
  and on the left for i1Pro, and his 9-page ColorMunki charts in place of the
  10-page ones. The old six were removed entirely rather than edited.
  A test now reads his files from a fixture and checks every field, so a value
  cannot be changed by accident again — which is how the previous set drifted:
  a ruler-marks change wrote one markers-per-patch value across all six and
  overwrote the per-chart values he had measured.
- **“Full layout setup” is back on the preset list** — on every built-in except
  the nine “by Pharmacist” charts, which is the rule Knut asked for. It is added
  to the displayed row only, never to the preset's stored name: that name feeds
  both the suggested project-folder name and the key custom presets are matched
  against, so marking it there would have renamed 121 suggested folders and
  orphaned every custom preset already saved.

### Added

- **Projects broken by the dotted-name bug are repaired when you open them.**
  Charts built before beta.16 under a name containing a dot had their files
  written under two different names, which left the project unmeasurable.
  ChromIQ now puts those files back under one name on open, so sheets you have
  already printed stay readable and nothing has to be rebuilt or reprinted.
  It renames only files it can prove came from that bug — a truncated name, no
  file already holding the correct one, the run's own `.ti1` confirming the full
  name, and the strip file that only ChromIQ's own layout engine writes. Every
  rename is recorded in `name-repair.json` inside the project, so it can be read
  back or undone by hand, and the record is written before anything moves, so an
  interrupted repair finishes rather than restarting. Set
  `CHROMIQ_NAME_REPAIR=dry` to see what it would do without doing it, or `off`
  to switch it off entirely.
- **Preferences ▸ Chart Layout jumps to the density your layout is saved under**
  when you switch instrument, and says so underneath, instead of landing on the
  first density and showing factory defaults — which read as “my settings are
  gone” when they were one box away. The paper you are working on never moves.

Gate: 7426 passed.


## v4.1.3-beta.16

Knut's beta.15 review, plus four faults nobody reported — three of which were
losing or hiding data, and one of which has been shipping since 4.0.0.

### Fixed — data, and the ones that were never reported

- **A project name containing a dot split its files in half.** ChromIQ builds
  every file of a run from the project name, and in several places it worked
  that name out by asking Python to remove the extension — from something that
  has no extension. Python then reads “.0mm” in
  `…-Portrait-w10.0mm` as the extension and removes it, so the `.ti2`, the
  printable pages and the strip data were written under a shortened name while
  the `.ti1` kept the full one. **The project could not be measured**: chartread
  was handed a name whose `.ti2` did not exist. Duplicate Run was greyed out,
  and reopening the project showed no chart pages. **120 of ChromIQ's 130
  built-in charts suggest a name with a dot in it**, so this was the normal
  case, not an exotic one. Fixed in the chart builder, the scanner-target
  writer, the reference-file importer and the image writer — the last two of
  which also broke the scanner→profile flow outright, because ArgyllCMS's
  `scanin` builds those filenames by joining strings while ChromIQ predicted
  them by stripping extensions. There is now one rule, in `core/stem_paths.py`:
  artefact names are built by joining, never by guessing what part of a name is
  an extension.
- **Duplicating a run dropped 17 of the 27 things it records**, including all
  five settings groups and the patch-set editor's own state, which its own
  documentation says cannot be recovered from the chart file. A duplicate now
  carries everything that describes the files it copied. `per_target_settings.md`
  §6.3 had required this all along.
- **A duplicate lost the “this chart does not match this measurement” warning**
  while copying both the chart and the measurement — so it handed back a chart
  that did not describe the measurement beside it, silently.
- **The “Your duplicated run is ready” window had never once opened.** It raised
  on the way up because one placeholder in its text was never given a value.
  Present since 2026-08-01 and shipped in 4.0.0.
- After deleting a run, a duplicate's record of where it came from pointed at
  whichever run had since taken that number.

### Fixed — from Knut's beta.15 review

- **Keyboard shortcuts in tooltips now show the keys your own keyboard has.**
  ⌘ and ⇧ were written into the text on every platform; a Windows user was
  shown a key they do not have. All thirteen translations re-synced.
- **The Dictionary card sits beside the Keyboard shortcuts card again.** Adding
  three cards in beta.15 pushed it onto the row above.
- **The three cards that had no icon now have one.** They were not the wrong
  icons — nothing was drawn at all.
- **The help sentence on the profile-run bar is no longer cut in half** when it
  wraps to three lines, or laid over the buttons when it wraps below them. The
  cause was an ordering one: the bar's height was worked out before it was told
  how wide it would be, so it was always sized for the previous window width.
- **Choosing a built-in chart with no project open no longer creates a project
  you did not ask for.** The guard added in beta.15 was defeated one line
  earlier: choosing a preset fills the name box with the preset's own name, and
  the guard then read its own suggestion as the user's answer.
- **The i1Pro preset list is in order.** Its A4 block interleaved the 7.5 mm and
  8.0 mm charts; the Letter and A3 blocks already read paper → patch width →
  patch count, and A4 now matches them. No other family's order changed.

### Changed

- **Preferences opens in about 0.7 seconds instead of 2.3.** The cost was one
  preview being redrawn up to thirty times while a recipe loaded, and discarded
  twenty-nine times. It is shared with Create Chart → Manual and the layout
  editor, so every preset load anywhere in the app got the same time back.
- The clip-strip preview no longer keeps the height of whichever band you looked
  at last when it is empty.

### Note on the Red River charts

An earlier note in development claimed the ColorMunki charts printed a blank
stripe where the logo belongs, and that a flag had been changed to fix it. That
was wrong: the flag is not read for that instrument, the logo band was already
printing, and the change altered nothing. It was never released. Knut's updated
Red River presets have arrived and are not in this build — they are waiting on
two questions about his own files.


## v4.1.3-beta.15

Knut's review of beta.13, in full. Every one of the faults he reported turned
out to be larger than it looked from the outside.

### Added

- **Three new help cards**, one for each of the tools that had none: “Design a
  custom patch set for a chart”, “Spot-read the colour of a surface”, and
  “Show or compare a chart's patch set in 3D”. Each explains what every button
  in the window does, and the patch-set card answers the question Knut asked
  directly — “New patch set” replaces what is in the window, “Add” extends it.

- **Keyboard shortcuts now appear in tooltips.** Hovering a button that has a
  shortcut shows it in brackets after the name — “Open Project (⌘O)”. The five
  main buttons, one per tab, had no tooltip at all before; they now carry both
  a name and their ⌘↵ shortcut.

- **Nineteen new i1Pro charts** with 7.5 mm patches, in A4, US Letter and A3,
  from 162 to 4212 patches. Two older A4-924p charts were withdrawn.

### Fixed

- **Help cards printed blank pages.** A table row that would not fit was moved
  two pages on instead of one, leaving a whole sheet carrying nothing but the
  repeated table header. Eight such sheets across the eighteen cards. “Overview
  of Main Actions” goes from 5 sheets to 3, and the folder guide from 12 to 9.

- **The patch size shown for a chart was wrong by a fifth.** All nine of the
  “by Pharmacist” charts reported patches 20 % larger than they are — 8.99 mm
  where the true size is 7.48 — because ChromIQ read the wrong figure for the
  chart's resolution and fell back to assuming 300 dpi. The two panels beside
  the preview now agree with each other and with the printed sheet.

- **The margin guide lines sat in the wrong place on later pages.** On any
  chart with roughly more than twenty-one strips a page, the top margin was
  measured to the strip labels instead of the first row of patches — 8 mm where
  38 is right. It also raised a false warning that the top margin was below the
  instrument's minimum, and overstated the strip length by 24 mm.

- **Settings in Preferences ▸ Chart Layout vanished when you switched
  instrument.** Changing the instrument reset the density box to its first
  entry, so ChromIQ looked for settings that had never been saved under that
  combination and showed its own defaults instead. Nothing was ever lost from
  disk — cancelling and reopening brought it all back — but there was no way to
  tell that from the screen. The tab now says which you are looking at, and
  explains that it opens on the combination your current chart uses.

- **Choosing a preset with no project name created one you did not ask for.**
  It made up a folder named after the date and built the whole chart into it,
  with no message at all. ChromIQ now asks for a name. Two further routes that
  could invent a project have been closed as well — including one where merely
  asking “is anything at risk here?” created the folder.

- **File dialogs opened in your home folder.** Eight of the nine started there
  rather than in your ChromIQ folder, including “Open Chart File (.ti2)”.

- **Help text sent you to a button that had moved** — and, worse, to a button
  that still exists in that spot and does something else. Preferences was
  described as being at the top left when it is at the top right.

- **Three tooltips told Mac users to press “Ctrl”.** The chart editor's Undo and
  Redo said Ctrl+Z while the Help card, two clicks away, said ⌘Z for the same
  key. Fifteen more hard-typed shortcuts were sitting in the translations, each
  wrong in its own language's spelling.

- **Importing a set of charts could quietly change every chart in a family.**
  The check that is meant to catch a chart that does not belong compared each
  batch against its own first file, so a difference shared by the whole batch
  passed unnoticed. It now compares against the family ChromIQ ships, and
  refuses rather than folding the difference in.

- **Importing chart-layout settings could overwrite the ones you had.** The
  import accepted any JSON file and replaced real settings with defaults.

- **The Start Measurement button lost its keyboard hint.** It was the only one
  of the five main buttons that did not show its shortcut.

### Behind the scenes

- The test suite could write into your real ChromIQ preferences folder. Only
  one test reached that far and it happened to guard against it, but nothing
  enforced it; the suite now redirects the preset store to a scratch folder the
  way it already does for the demo projects.

## v4.1.3-beta.14

### Added

- **A "Close Project" button.** Third along the top left, beside "Open Chart
  File". It puts ChromIQ back to the way it looks on a fresh install, with no
  project open. Nothing is deleted and nothing on disk changes — every run,
  chart, measurement and profile stays exactly where it is, and "Open Project"
  brings it all back. Only what you have typed and not yet used is let go: the
  name in "Printer profile project name" and the run description beside it. A
  confirmation window explains all of that before anything happens, and the
  button is greyed with a reason when there is no project to close.

- **A greyed tab now tells you why.** During a measurement or a profile build
  the other tabs are locked; hovering one used to say nothing at all, which
  read as a fault rather than a lock. Each greyed tab now explains what is
  running and when it will come back — and its own explanation is put back
  afterwards, so a verification run's "not for a verification" note survives a
  measurement.

- **A keyboard shortcut for the top-left buttons.** ⌘O / Ctrl+O opens a
  project, ⇧⌘O / Ctrl+Shift+O opens a chart file. Both obey the same locks as
  the buttons themselves.

### Fixed

- **ChromIQ could create a project you never asked for — a third way.** Simply
  opening a loose chart file with nothing loaded was enough: the question "is
  this chart inside my project?" created one to compare against, leaving a
  folder named after the date beside your real work. The app then thought it
  was working in that phantom, and the next chart you built went into it.

- **Closing the Soft-proof window could stop ChromIQ noticing that anything
  had finished.** Opening Soft-proofing and closing it again quietly detached
  the part of ChromIQ that listens for a tool completing. The next measurement
  would read the whole chart and then appear to hang for ever: the tabs and the
  buttons along the top stayed greyed, because nothing was left to hear that it
  had ended. Only quitting and reopening cleared it.

- **Soft-proofing removed the picture you were looking at.** Changing the ΔE
  threshold, the rendering intent or the highlight colour started a new proof
  and deleted the previous one's files immediately — so the preview went blank
  and "Save proof" quietly did nothing while still looking available. The old
  files are now kept until the new proof is ready.

- **A patch set you loaded was not the one ChromIQ built.** After loading an
  i1Profiler patch set or a .ti1 and pressing "Generate Chart", ChromIQ could
  quietly build a completely different chart from a fresh patch calculation —
  measured, two patches in and 525 out, with no message beyond a line in the
  log. It happened for two separate reasons: in Guided mode the loaded set was
  ignored outright, and in Manual mode the act of binding the set to a run
  reset the patch-recipe settings, which ChromIQ then read as you having asked
  for a different chart. Unlocking "Edit patch recipe (override preset)" and
  changing a setting still gives you a fresh chart, as it always did.

- **Loading a second patch set discarded the first.** After loading a patch set
  and then loading another — or having a second load fail — the first one was
  deleted from disk while ChromIQ still believed it was in use. Pressing
  "Generate Chart" then silently built a completely different chart from a
  fresh patch calculation, with only a line in the log to say so.

- **A wrong ArgyllCMS path could lock you out of the app.** If a tool could not
  start at all — a mistyped path in Preferences, a moved installation — nothing
  ever reported that it had failed. The window stayed greyed as though the
  build were still going, including Preferences itself, which is the one place
  the path could have been corrected. The only way out was to quit and restart.
  ChromIQ now says which program it could not start and points at the setting
  that fixes it.

- **The "Close Project" button stayed greyed after generating a chart or
  opening a project.** It was watching the wrong thing.

- **Building a chart left the rest of the window live.** You could switch to a
  different project, open another chart, or open the Tools menu while targen
  and printtarg were still writing into the current run. A measurement and a
  profile build had always locked those buttons; a chart build now does too.

- **Print Chart's settings were lost when you closed the project.** A change to
  Rendering intent made on the Print Chart tab was not written down if you
  closed the project from that tab — the same change made on any other tab was
  kept.

- **A measurement and a profile build running together unlocked the tabs too
  early.** Whichever finished first re-enabled everything, leaving the window
  open for editing while the other was still running.

- **ChromIQ left large temporary files behind.** Soft-proofing wrote a fresh
  set of full-size TIFFs for every proof — around 60 MB — and never removed the
  previous ones, so nudging the ΔE threshold a few times could leave hundreds
  of megabytes on disk until the next reboot. The patch-set editor's "Apply"
  left a complete chart behind every time it ran. Six more places did the same
  on a smaller scale. All are now cleaned up.

- **The patch-set editor described what it does incorrectly.** Its "Overwrite"
  window said the page layout was carried across and locked. Neither was true:
  only the patch set moves, the layout comes from the Create Chart tab, and the
  page-layout panel stays editable. It also said measurements were "kept" when
  they are moved into the run's "old" folder. The window now says what actually
  happens.

- **A project deleted outside ChromIQ came back.** If "restore last session"
  was on and you had removed the folder in Finder, ChromIQ still believed the
  project was open and would recreate it.

- **A new project no longer starts with a name you did not choose.** The
  "Printer profile project name" box was pre-filled with "ChromIQ Test Chart",
  so a brand-new install showed a location line pointing into a project that
  did not exist. The box now starts empty, and pressing "Generate Chart"
  without a name asks for one instead of inventing "Printer_Paper_Type_Instr"
  plus the date.

- **Japanese and Chinese folder guides read correctly.** Lines no longer begin
  with a comma, a full stop or a dash left stranded at the margin.

## v4.1.3-beta.13

### Fixed

- **Closing a window could crash ChromIQ.** Three buttons and labels were put
  back by a timer that outlived them — the scanner window's "Saved ✓" flash for
  1.4 seconds, the Measure tab's status message for **8**. Close the window
  inside that time and the timer reached for something that no longer existed.

- **Two paths created a project you never asked for.** Opening the Tools menu
  with nothing loaded was enough to make ChromIQ name a project, and the next
  thing you did created the folder. Worse, the patch-set editor's "Save & apply"
  wrote its chart into that invented folder — leaving a folder with no project
  in it that ChromIQ could never find again — and then made a second, real
  project beside it. Applying a chart with no project open now says so and
  changes nothing.

- **The Build Profile tab stayed clickable during a measurement.** It was
  disabled when the measurement started and re-enabled three lines later by
  another part of the same code, so you could walk into a build mid-read.

## v4.1.3-beta.12

### Fixed

- **A table row no longer leaves its bottom edge on the next page.** Knut
  reported "an empty line below the header row, before next row with content
  starts" on the "Overview of Main Actions" and "Where are my files?" cards.
  The rule that keeps a row off a page break was ending the page *inside* the
  row above it — so every cell's text landed on the right page while the row's
  own padding and closing border were painted overleaf, under the repeated
  header. A straddling row is now moved whole.

  **This costs paper**, and the two cards with very tall rows pay for it:
  "Overview of Main Actions" goes from 3 pages to 5 on A4 and 3 to 4 on Letter,
  "Where are my files?" from 9 to 12 and 10 to 12. A row that will not fit is
  moved down whole, which leaves the foot of the sheet before it blank. Every
  other card is unchanged.

## v4.1.3-beta.11

### New

- **Twelve more i1Pro charts.** Knut's 8 mm line-up is complete: the same eight
  patch counts on **US Letter** as on A4 (156 up to 3,432), an **A4-3432p** to
  finish the A4 run, and three on **A3 landscape** (1,144 / 2,288 / 3,432) laid
  out on a 44-column grid. Nineteen charts in all, grouped by paper in the
  preset list and climbing by patch count inside each group — you pick the
  sheet in your printer first.

  The Letter charts keep their own right and bottom margins (9 mm and 15 mm
  against A4's 6 and 19). That is deliberate: Letter is 18 mm shorter than A4,
  so it does not need A4's deeper bottom margin to keep a strip inside the
  i1Pro ruler's 240 mm travel.

## v4.1.3-beta.10

### Fixed

- **The 8 mm i1Pro charts printed without their ruler marks.** Knut, on the
  A4-2288p chart: *"the markers should be active so this is a bug. It was not
  intended."* All nineteen of his exports ask for marks on and five to a patch;
  the family's shared recipe said off and three, and because every chart in the
  family is built from that shared recipe, **all seven of them** lost the marks
  whatever their own export said.

- **The A4-2288p chart's stored setup rebuilt a different chart.** Its recipe
  described a nine-step colour cube where the chart was built with eleven, so
  "Load setup from preset" offered a design that regenerated other colours from
  the second row on. Knut re-exported it; the chart and its setup now match, and
  all 80 bundled charts regenerate their patch sets colour-for-colour.

## v4.1.3-beta.9

### Fixed

- **The folder guide's vertical lines now reach the folders they point at.**
  A folder whose explanation ran to more than one line had a gap between its
  own connector and its first child's, so the diagram read as dashed — below
  `run1/` and `verifications/` especially (Knut). Every continuation line now
  carries the level the row opens, and the top-level folder gets its own
  vertical for the first time. On screen, on paper, and in
  "Where are my files.txt".

- **The CMYK+N card's steps are a real numbered list.** They were literal
  characters — `1)` with no indent and sub-points at the same margin as the
  text around them. They now read `1.` `2.` `3.` with the text indented under
  the number and item 5's three sub-points as a proper bulleted list, on screen
  and in print alike, matching every other card (Knut). Still one printed page.

- **Opening the Tools menu with no project open could invent a project.**
  Asking where the working folder is was enough to make ChromIQ name one and
  keep the name, so the next action created a folder nobody asked for. It now
  asks whether a project is open, which creates nothing.

### Known

- The first-run sentence on the Profile-run bar is clipped at some window
  widths — three of its four lines at 1200 px, and at 900–1000 px its second
  line is drawn over the icons beside it. It has always been too tall for the
  space; it only became visible when the text stopped being invisible in
  beta.8.

## v4.1.3-beta.8

beta.7 fixed the loud half of a fault and made the quiet half worse. Both are
closed here.

### Fixed

- **Settings could follow you from one run to another.** ChromIQ marks the
  chart rows as "belonging to the build" while a chart is being made, so the
  run change the build itself causes cannot reset them. That mark was only ever
  taken down when a build FINISHED — so a Generate that was refused, that
  failed to estimate its patch count, or that you cancelled left it up, and the
  next run or calibration you clicked never received its own settings. On
  screen: a run with a 17 mm margin, a refused Generate, one click to
  Calibration, and the calibration showed 17 mm.

  beta.7 widened this without meaning to: before it, a stale mark suppressed
  only part of the panel; after it, all of it.

- **The "by Pharmacist" charts still rebuilt themselves as a different chart.**
  beta.7 said this was fixed and it was not — that family never claimed its
  rows at all. Pressing Generate once, changing nothing, turned TC3.00's 300
  bundled patches into 504, with no error to show for it.

- **Choosing "Default" left the previous preset's design on the run.** One
  click was enough to reproduce *"a previously created patch set setting is
  there instead"*: "Default" builds a fresh chart through targen and has no
  design of its own, but it said "leave the record alone" rather than "this
  chart has no design".

- **The first-run guidance was invisible** — black text on the black masthead
  (1.11:1 for the two labels, 1.55:1 for the sentence, where readable text
  wants 4.5:1). Both style hooks existed and nothing used them.

## v4.1.3-beta.7

### Fixed

- **The first "Generate Chart" after loading a built-in preset failed, or built
  the wrong chart.** On a fresh project, loading a preset and pressing Generate
  reported *"Nothing for targen to generate"* over an empty preview — with
  "Edit patch recipe (override preset)" untouched, and targen never involved in
  the preset at all (Knut).

  Loading a preset builds its own patch set and then moves the Profile-run bar
  onto the new run. On a fresh project that is a change of run, so the rule that
  opens an unvisited target on its defaults fired and reset the chart rows —
  and the factory default for "Total Patch Count" is zero. The preset's own
  binding no longer matched, so Generate abandoned the preset's patch set and
  fell through to targen. Rows that belong to the build on screen are now left
  alone; a genuine switch to another target still opens on its defaults.

  **On the "by Pharmacist" presets it was worse and silent**: automatic patch
  count is on there, so no error appeared and a different chart was built —
  TC3.00's 300 patches came out as 504, with no warning.

  This shipped in **4.1.2** and is not a beta regression; every 4.1.3 beta has
  it too.

## v4.1.3-beta.6

Knut's wording batch for the help cards, and the guard that should have been
there when the print sizes were fixed.

### Changed

- **Every help card names the thing it is telling you to click.** "the bar" is
  now "the Profile-run bar" — the name its own table gives it — in all nine
  places that said otherwise, and "card" is "help card" throughout, so a printed
  page still says what it belongs to when it is read away from the app (Knut).

- **Getting started ▸ "1. Create Chart"** now also points at the ready-made
  charts behind the "Built-in presets" button and at Tools ▸ Charts & patch sets
  ▸ "Edit / create chart patch set" for designing the colours yourself.

- **Getting started ▸ "3. Measure"** explains the overlay: "Each patch shows:"
  and its three choices, "Show only measured patches", and the progress bar
  above the preview.

- **"Open a project" is now the first entry** under "More than one way to do
  most things", and it names the file to look for — "project.json", inside the
  profile's own folder — or the folder itself.

All twelve translations updated with it, using each language's own names for
the controls it quotes.

### Fixed

- **Nothing was stopping the printed help cards going back to point sizes.** The
  comment in the print style sheet claimed a test guarded it; there was none,
  and the rule next door matches only margins. A font size in `pt` is resolved
  against the screen's DPI, which is what made the cards print a quarter smaller
  on macOS than anywhere else (fixed in beta.4). Reverting every size to `pt` was
  proven to slip through unnoticed; it now fails.

### Known

- The help-card body text is **14 px**, which measures as Times New Roman 11–12
  (x-height 1.914 mm against TNR 11's 1.774 mm). The Measurement Report's body
  is 12 px, below TNR 10 — that is the document that is genuinely small.

## v4.1.3-beta.5

### Fixed

- **A chart could carry a record of a design that never built it.** Knut spotted
  it from the outside — he took a 1,144-patch preset as a basis, built a
  different chart over it, and the stored setup data went on describing the old
  one; charts made from that chart inherited the same wrong record. He was
  right, and it reaches further than the exports he sent: these records live in
  your own saved Create Chart presets, so an affected entry offers the wrong
  design as the starting point for the next one in "Load setup from preset".

  Saving a chart's layout has always been allowed to leave its creation recipe
  alone, which is correct for a layout-only save. A REBUILD from a different
  patch set was doing the same thing, so nothing ever cleared the old design.
  There is now a third state — *this chart was not built from a stored design* —
  and loading a patch set uses it, so the previously selected preset's design
  is no longer stamped onto a chart it does not describe.

  Existing records are not rewritten: a chart already carrying the wrong design
  keeps it until it is rebuilt.

## v4.1.3-beta.4

Knut's help-card batch. Chasing a heading that printed on its own turned up the
reason: the rules that lay out a printed card were measuring a document they had
already destroyed, and pages of it were never reaching the paper.

### Fixed

- **Printed help cards were losing whole pages of text — silently, and on
  paper.** A `QTextDocument` lays itself out lazily, and changing a block in one
  that is only half laid out does not make the geometry stale, it DESTROYS it:
  every element below the change collapses to nothing. Each of the four
  pagination rules measures the document and then edits it, so each could trip
  it. The dictionary card printed **29 of its 79 entries**; the other 50 existed,
  paginated, and were simply not on any sheet. The card looked finished — it
  ended with a heading and a page number.

  This has been shipping. On US Letter the glossary has been losing its last
  entries since the rules were introduced; 4.1.3-beta.3 widened it to A4. Every
  rule now takes its layout from one place that finishes the layout first, and
  every card on A4, Letter and A5 has been read back out of the PDF word by
  word: nothing is missing.

- **Help cards printed a quarter smaller on macOS than anywhere else.** Font
  sizes were in `pt`, and Qt resolves those against the primary screen's logical
  DPI — 72 on macOS, 96 elsewhere. So 10.5 pt body text was 11 px on a Mac and
  14 px on Windows, Linux and in every test we ran, while the folder guide's
  directory tree kept its absolute 12 px and towered over the text around it
  (Knut, A2). Every size is now in `px`, so the printed page is the same
  everywhere and what the tests measure is what comes out.

- **A card title no longer wraps.** "Calibrate my printer (and how that differs
  from a profile)" ran to two lines. The `h1 { font-size: 19pt }` meant to
  control it was dead — Qt fixes an `<h1>`'s size from its own default and
  ignores the style sheet, inline styles, and every unit (measured). Titles are
  a styled paragraph now, and the longest one fits with room to spare (A3).

- **A section heading could print alone at the foot of a page**, its text
  overleaf — Knut's "Instrument" in the dictionary card (A5). The rule that
  exists to prevent this judged which page a block was on by the top of its box,
  and a block can start in the last pixels of a page while its first line falls
  on the next. It judges the line now. A second fault in the same rule abandoned
  every later heading in a card once it met one it could not move.

- **A blank line at the END of clip-border text now prints.** Leading and
  interior blank lines came back in beta.3; the last one was still swallowed,
  because `splitlines()` treats a final newline as a terminator rather than a
  separator (Knut). Putting a space on the line worked, but an invisible space is
  no answer — any editor that trims trailing whitespace throws it away.

### Known

- On US Letter, three cards still end with a page holding only the closing line.
  Their content is 2–4 % taller than a Letter page; no typographic rule fixes
  that, only shorter cards.
- A table row that meets a page break still stretches to the page bottom instead
  of ending under its last line (Knut, A1). Qt grows the last row on a page, and
  the honest fix is to split the table at each break — its own piece of work.

## v4.1.3-beta.3

The preview window beta.2 put in front of the print dialog is gone — and taking
it out uncovered the fault it had been showing all along.

### Fixed

- **Help cards printed at a third of their size on macOS.** ChromIQ asked the
  printer to work in the 96-dpi units the cards are written in. A PDF writer
  agrees to that; a printer does not — macOS snaps the request to a resolution
  the queue actually has (96 became 300 on both printers here) while still
  reporting its pixels at that resolution. Dividing those by 96 read a 180 mm
  page as 562 mm, so every card was laid out for a sheet three times too wide
  and then squeezed onto the real one: microscopic text crammed into the top
  third, and 3 times too much of it on each page. Every card, both common paper
  sizes. It reached only the printer — "Save as PDF…" came out the right size
  throughout, which is why nothing looked wrong until a preview drew the
  printer's page on screen. Cards now print at the printer's own resolution,
  and all 18 cards on A4, Letter, A5, A6, Legal, landscape and wide margins
  come out page-for-page identical to the PDF.

  Linux was not affected — its print engine takes the resolution it is given.
  Windows should not be either, for the same reason, but that has not been run.

  The saved PDFs shift very slightly with this: the printable width used to be
  rounded down to a whole device pixel and is now not, so the text column is
  0.35 mm wider. Page counts are unchanged on every card.

- **A help card could run to half again as many pages on US Letter.** Keeping
  table rows off page breaks put the break directly after a repeating header
  row, and Qt then had to reprint that header on the new page: one such break
  cost three pages. The folder guide finished at 14 pages on Letter where the
  same card on A4 took 9. It now moves the whole table down instead: 11 pages,
  with no row cut in half on any card at either size. A4 is unchanged at 9.

  Five other cards lost pages too, one of them eight. Letter still has one
  near-empty page in the folder guide, where a heading sits alone above its
  table — beta.2 had four.

- **Printing no longer changes the print job's settings.** Painting a card left
  the printer at 300 dpi even if the user had chosen 600.

### Changed

- **Print… opens your system's print window again, with no preview window in
  front of it.** ChromIQ cannot put a preview inside that window: on macOS the
  pane Apple draws there belongs to a kind of print job Qt does not use, the
  Windows print dialog has no preview at all, and Qt hides the one in its own
  Linux dialog. To see the pages before they are printed, use "Save as PDF…"
  beside the button.

## v4.1.3-beta.2

Knut's second batch, and it turned out to be one fault wearing several hats: the
printed Help cards were never being paginated, so almost everything he reported
about them had the same cause. Plus his seven new i1Pro charts, two withdrawals,
and the full translation pass.

### Fixed

- **Printed Help cards were laid out for a page ChromIQ never asked for.** The
  document was handed a text width instead of a PAGE, which sends Qt down a
  different path: it re-lays the card at the PRINTER's resolution and adds a
  2 cm margin of its own. Three of the reports follow from that single line.
  Every card printed into a 140 mm column on a 180 mm page. The folder guide's
  section headings and its whole directory tree came out as an unreadable
  smudge, because the cards are written in pixels and a pixel meant something
  different on a 720 dpi printer than on a 96 dpi screen — which is also why the
  same bug looked different to different testers. And the workflow diagram was
  clipped at the right edge and printed again on the next page.

- **Bullets and numbered lists printed as one continuous block.** Two causes,
  both now fixed. Qt's rich-text engine accepts a margin in pixels and silently
  ignores one in points, so a stylesheet written in points has no spacing at
  all — no blank line above a heading, no gap between list items, no indent
  under a dictionary term. And a card whose body is plain text (the CMYK+N one)
  was being pasted into HTML, where newlines simply vanish.

- **The steps named the wrong tab.** "Print an existing test chart" told you to
  go to Measure. The table of tab names was numbered from zero with four
  entries; the steps are numbered from one across five.

- **"Save as PDF" offered "Untitled.pdf".** ChromIQ now asks for the file name
  itself, with the card's own title filled in.

- **The Help window dropped behind the main window** after the print or save
  panel closed, so you had to reopen Help to get back to the card.

- **The ruler-marker warning was drawn on top of the strip labels and the
  dashes.** It now sits below the sheet, outside the page, centred — in a band
  reserved before the page is scaled, because the frame around a sheet that
  carries its own white margin can be zero pixels wide. Its wording is Knut's.

- **Keyboard shortcuts were spelled in macOS symbols everywhere.** ⌘1 is Ctrl+1
  on Windows and Linux, and the card now says whichever is true where you are
  reading it.

- **Blank lines in the clip-border text were dropped** at the first and last
  line. They are writing space, and they are all kept now, for every content
  option that takes text.

- **"Export template" wrote only the strip's measurements**, never the content
  you could see in the preview. It now exports what the preview shows for any
  content option; with the band switched off it still writes the blank,
  exact-size design canvas that button was made for.

### New

- **Every printed page carries the ChromIQ wordmark and the five-segment
  spectrum bar**, the card's name from page two on, and a page number centred on
  the page rather than tucked into the corner.

- **The printing rules Knut asked for**: a blank line above every heading, no
  heading stranded at the foot of a page away from its text, no table row cut in
  half by a page break, and a table that spans pages repeating its header row at
  the top of each one. They live in a module the Measurement Report shares, so
  it can adopt them next; today the report uses only the whole-table rule it
  already had.

- **Print… now shows a preview** before the system print dialog, which on macOS
  shows none of its own. *(Withdrawn in beta.3 — see above.)*

- **Seven new i1Pro charts** on A4 with 8 mm patches — 156, 312, 572, 1,144,
  1,716, 2,288 and 2,860 patches, one 22 × 26 grid, 572 to a sheet. Knut's own
  i1Pro charts are now listed in ascending order within their block, like the
  ColorMunki and i1Pro 3 Plus ones.

- **"Imported image" can carry text too.** Only the Notes box fills itself in,
  so only the Notes box switches the Text field off.

- **The strings this work added are translated in all twelve languages** — 40
  of them, with no English placeholders among them. (The catalogues as a whole
  are not finished: each language still carries roughly 25 long strings from
  earlier work that read as English. Those are on the list for GA.)

### Changed

- **Two built-in charts were withdrawn** at Knut's request: the i1Pro
  A4-495p-1page-Landscape, and the i1Pro A4 "TC9.24 by Pharmacist" that had been
  parked since its bundled page disagreed with its own reference. Nothing on
  disk points at a built-in preset, so **a project built from either one still
  opens, still reloads and still restores its used chart** — only the dropdown
  rows are gone. The ColorMunki A3 TC9.24 is a different chart and stays.

- **The clip band's fit and move fields now apply to the ChromIQ branding as
  well as to an imported image**, and they are the same stored fields — so a
  preset that carried an image placement applies that placement to branding too.

- The clip area reported in Preferences follows the paper of the recipe loaded
  there instead of always reporting A4.

- **Blank lines you typed into the clip-border text are now printed as you typed
  them.** A saved preset or recipe whose text begins or ends with blank lines
  will print a taller band than it did in beta.1. No bundled chart is affected —
  every built-in's clip text is four lines with no blanks.
- **"Imported image" now honours the clip Font and Size** as well as the Text.
- **The chart preview shrinks a little** while the marker controls differ from
  the sheet on screen, to make room for the caption underneath it.
- **No built-in preset is parked any more.** The greying mechanism stays; it
  simply has nothing in it.
- **Print… opens a preview**, not the system print dialog, and saving a copy is
  now its own button beside it. *(The preview was withdrawn in beta.3; the
  separate button stayed.)*
- **The i1Pro preset list is in a different order**, so entries you knew by
  position have moved.

### Known

- The seven new i1Pro charts are laid out with a **6 mm right margin**, while
  ChromIQ's own i1Pro seed asks for 9 mm — their other three margins match it
  exactly. They ship exactly as Knut authored them, so the Measured-from-Preview
  panel will flag the right edge on all seven until it is decided which of the
  two numbers should move.

### Internal

- `paginate_tables` moved from the Measurement Report into a shared
  `ui/pdf_layout.py`; the report keeps its behaviour and its tests.
- One of the seven imported presets carried a colour-set sidecar claiming 1,200
  patches beside a 2,288-patch chart — "Load setup from preset" would have
  offered to regenerate it 1,088 patches short. The importer now re-points the
  patch count as well as the instrument and paper, and a test pins it.
- `docs/dev_builtin_presets.md` gained the missing procedure for removing a
  built-in for good, and lost a false claim that Guided mode depends on one
  particular preset plus two citations of test files that do not exist.

## v4.1.3-beta.1

Knut's 2026-08-23 batch. The ruler helper markers turn out to have been right on
paper all along — it was the preview that was lying — and the clip-border panel
was dead on a ColorMunki. Help cards can now be printed.

### Fixed

- **The preview was counting two combs of ruler dashes at once.** Knut reported
  that "Markers per patch" drew five dashes when set to 4 and seven when set to
  6, unevenly spaced. The printed sheet was never wrong: the geometry draws
  exactly the number asked for, every gap identical, with the outer dashes
  centred on the spacers — the design he specified. What was wrong is what the
  screen showed. A sheet keeps the dashes it was *generated* with, and the live
  overlay drew the *current* spin-box value over the top, so the preview showed
  the union of the two combs: 3 printed + 4 proposed = 5 dashes per patch,
  unevenly spaced; 3 + 6 = 7. Every number he counted falls out of that. The
  overlay now says so — while the controls differ from the sheet in front of
  you, the dashes are drawn in the accent colour under the caption "Markers not
  on this sheet yet — press Generate Chart", and go back to plain black once the
  two agree. Dash positions are rounded rather than truncated, so the overlay
  lands on the printed ink instead of half a pixel below it, and the white halo
  narrows and then gives way when dashes are close instead of flooding the gaps
  between them.

- **The clip-border Preview and "Clip area" work on a ColorMunki.** They were
  dead for every content mode on a ColorMunki or SpectroScan preset — an empty
  box and a long dash — while the band was printed onto the sheet all the same.
  The panel built its geometry for an i1 or i1Pro 3+ and answered "no band" for
  anything else; it now asks the same question the renderer asks. A second cause
  went with it, and that one was never instrument-specific: the preview worked
  the band width out from the page margins rather than from the recipe, so wide
  margins erased the clip area on an i1 too. "Export template (PNG + PDF)" was
  behind the same guard and did nothing on those instruments.

- **A disabled text box now looks disabled.** The clip-border Text field is
  switched off in Notes-box mode — the notes design fills itself in — but it was
  pixel for pixel identical to a live one, so it read as editable and its
  contents looked ignored. Both themes were missing a rule for text boxes; the
  field's label greys with it now. The same box in ChromIQ-branding mode is
  live, and now visibly so.

- **"Also export a PDF" was exporting charts without their helper markers.** The
  TIFF had them, the PDF silently did not, and both come out of the same tick of
  Generate Chart.

### New

- **"Show markers for: Top/bottom · Sides".** Two tick boxes in Ruler helper
  markers, so the set you do not need is simply not printed — Knut: *"especially
  as the strip markers are the most useful for measuring."* The set you keep
  reaches into the corners as well: the corner trim only ever existed to stop
  the two sets colliding, and with one of them off there is nothing to collide
  with. Carried in the recipe, so it saves and loads with a preset, and if you
  leave both unticked the panel says plainly that nothing will be printed.

- **Help cards can be printed.** A Print… button on any open Help card opens
  your normal print dialog, which is also where "Save as PDF" lives — handy for
  the keyboard shortcuts, or a workflow to follow at the printer. Every card
  kind prints, the glossary and the step lists included, and the Getting-Started
  card keeps its workflow diagram.

- **ChromIQ branding can be placed.** *"For Imported image option, then there
  are fields to position the image. Why are those options not available for
  ChromIQ branding?"* — they are now, and they are the same fields. "Content
  fit" and "Content move" scale the wordmark and move it across and along the
  band, and your own lines under the wordmark move with it. Rotation stays an
  image-only transform, because the branding always reads up the strip and
  "Flip 180°" is how that is turned round.

### Changed

- **Every tick box in "Measured from Preview" has its own ⓘ.** There was one
  icon against the first of three, carrying a single explanation of the panel
  and of all three boxes at once. Each box now answers for itself, and the
  overview of the numbers sits on the numbers.

- **Worth knowing if you have your own presets.** The clip band's fit and move
  fields now apply to the ChromIQ branding as well as to an imported image, and
  they are the same stored fields — so a preset that carried an image placement
  will apply that placement to branding too. The "Clip area" figure for an i1 or
  i1Pro 3+ can also read slightly differently from before, because it is now
  worked out the way the renderer works it out; a clip template exported earlier
  was sized to the old number and is worth exporting again.

### Internal

- The printed Getting-Started card was clipping its workflow diagram at the page
  edge and repeating it on the next page, because the picture was placed at a
  fixed size instead of the page's. The size now comes from the printer the user
  chose, so it is whole on A4, Letter, Legal, A5, A6 and landscape alike — the
  first version of this fix worked on A4 only and left A5 exactly as it was.
- Scaling the clip branding to an extreme value crashed the panel outright
  (Pillow refuses a glyph that large). It is capped now, and a branding that
  cannot be drawn leaves the band blank instead of taking the window with it —
  which needed a second fix, because the handler that promises that called a
  logger the module did not have and raised `NameError` instead. The same
  missing logger sat behind the helper-marker handler, unnoticed since 4.0.0.
- The marker overlay rebuilds its geometry with the chart's own patch count, so
  a matching overlay really does mean "these are the dashes on the sheet".
  Without it an area-first chart could be described by a comb nothing like the
  printed one.
- The two "Show markers for" boxes are stacked rather than side by side: on one
  line they made the Ruler-helper-markers group the widest thing in Expert
  Options and drove the whole column into horizontal scrolling.
- A help card that cannot be printed now says so instead of doing nothing. (A
  cancelled print dialog still says nothing, which is the point of cancelling.)
- The clip area shown in Preferences follows the paper of the recipe loaded
  there, instead of always reporting A4.
- The preset round-trip test was comparing several fields against their own
  defaults, so a dropped one would have passed unnoticed. It now sets every
  field, and a new test keeps it that way.

## v4.1.2

A polish release. ChromIQ starts in about half the time, tabs switch the instant
you click them, and a long list of small frictions in Create Chart, Measure and
the in-gamut module are gone. Nothing about how charts are made, printed,
measured or profiled has changed.

### Changed

- **The app opens in about half the time.** Roughly 5.7 seconds to a usable
  window before, about 3.0 now. Four separate things were costing that: the
  splash screen spent a full second inside the toolkit waiting for something
  that never happened, four separate filters each had to look at every event the
  app produced, the tabs were styled twice because the window was built assuming
  dark mode before the real theme was known, and the tab strip was restyled two
  or three times over with identical values.

- **Switching tabs is no longer sluggish.** Clicking a tab took about a quarter
  of a second before the tab appeared; it is now under a hundredth. The thin
  line under the tab bar was drawn in the current tab's colour, so every switch
  re-drew every control in all five tabs — around 26,000 of them.

- **Patch sample area is limited to what your patches can actually give.** On a
  chart with six-sided patches the area ChromIQ reads runs out of room sooner
  than it does inside a square one, and the neighbouring patch is flush against
  it — so a reading area a little too large picks up the colour next door on
  every patch at once. ChromIQ now works the limit out from the shape of your
  own patches instead of leaving you to guess. Square patches are unaffected.

- **Guided mode says what it keeps fixed**, and no longer applies settings you
  cannot see. Options Guided does not offer can no longer be stored by "Save as
  Defaults", and "Patch-by-patch mode" is now available there.

- **The ruler helper markers moved into Create Chart**, next to the chart they
  belong to, with a "markers per patch" control.

### Fixed

- **Create Chart no longer loses what you built with.** Pressing Generate could
  put the tab back into Manual with a different instrument, paper size and
  layout — whatever that run had stored from an earlier session — moments after
  your chart appeared. What the chart was built with now stays on screen.

- **Reading a chart with a scanner no longer gives up on six-sided patches.**
  When you place the four corners yourself, ChromIQ no longer asks the scanning
  step to work the perspective out as well; it never used that answer, and on a
  honeycomb it collapsed and took the whole scan with it. Nearly one scan in
  four failed or hung; now none do, and every colour comes back identical.

- **The in-gamut chart no longer offers colours your profile cannot print**, and
  a profile that can print nothing no longer gets the largest chart. It also
  starts from the chart you set up in Manual, and opening a run is quicker.

- **Your Measure settings stop changing when you switch runs**, and settings
  saved before this release still work.

- **Guided says which measurement options belong to Manual.** "Don't save
  spectral data" is one of them: Guided never applied it, but it looked as
  though it might. Guided still saves spectral data — it now says so instead of
  leaving you to wonder.

- **The chart preview no longer draws a white border twice.** Charts from the
  layout engine carry their own paper margin and the preview was adding another,
  so the sheet looked as if it had a wider white edge than it has.

- **Dialogs opened from a tab no longer borrow that tab's colour.** The
  measurement report showed a pink trend line opened from one tab and a green one
  from another, and in light mode those dialogs were missing the frame they have
  everywhere else.

- **The log text no longer stays bold after switching to dark mode.**

- **"Show overlay from existing measurement" explains itself** when there is no
  measurement to show.

- **The clip border prints its ChromIQ logo and your own lines together**, and
  its preview shows the size it will actually print.

- **On a machine without ArgyllCMS, the "not found" message is reachable and
  correct.** It could open behind the start-up picture with no way to reach it,
  and it gave every user macOS instructions regardless of their system.

### Notes

- Two switches are available if the new start-up behaviour ever misbehaves:
  **Classic splash screen** in Preferences → Beta, and the environment variable
  `CHROMIQ_SEPARATE_FILTERS=1`.
- Hexagonal charts in the scanner and camera tools remain opt-in under
  Preferences → Beta. A sample pack is attached to the beta releases for anyone
  who wants to try them.

## v4.1.1

### New

- **A set of 24 built-in charts for the i1Pro 3 Plus**, made and measured on
  paper by soul-traveller — the same treatment his ColorMunki charts had, for
  the other instrument. There is a size for every job: 84 patches on one sheet
  up to 2,016 across six A3 sheets, on A4, US Letter and A3.

  Pick one under **Create Chart → Manual → Presets**, or from the magenta list
  button next to the GUIDED / MANUAL switch, where they have their own
  **i1Pro 3 Plus** section. They are kept apart from the i1Pro charts on
  purpose: these layouts are cut for the 3 Plus.

  Every chart leaves a 40 mm run-in at the top so the instrument clears the
  first patch, 20 mm of white paper at the bottom to finish a strip on, and a
  28 mm band down the left for the instrument to run up before it reaches the
  first patch — the chart's details are printed in that band for you. Patches
  are 16 mm wide, except the two 84-patch quick charts, which use 25 mm.

  The colours are fixed, but the layout is not: change the paper, the margins or
  anything else and press **Generate Chart** to re-flow the same patches.

### Changed

- **The preset lists now name each instrument group the way the Instrument field
  does.** The headings in the **Presets** dropdown and in the ★ overlay used
  short names — "ColorMunki", "i1Pro" — which hid who the charts are for: the
  i1Pro charts suit an i1Pro 2 and an i1Pro 3 as well. The headings now read
  **ColorMunki / i1Studio / ColorChecker Studio**, **i1Pro / i1Pro 2 / i1Pro 3**
  and **i1Pro 3 Plus**, exactly as the Instrument box lists them, and the
  dropdown shows a proper heading above each group instead of only a dividing
  line. Chart and folder names are unchanged.

### Internal

- The importer that stages Knut's exported charts is now family-driven
  (`scripts/import_knut_presets.py <family> <folder>`), so a future line-up is a
  table entry rather than a second script. It still rejects any export that
  differs from its family's shared recipe outside the fields one chart may own,
  and re-points the colour-set recipe at the chart it actually built — which all
  24 of these needed.

## v4.1.0

Everything reported against 4.0.0 and 4.0.1 by soul-traveller is fixed — verified
by him on real hardware — and two features he asked for are in. The ColorMunki
also gains a complete set of ready-made charts, which he made and measured on
paper himself.

### New

- **A new set of 45 built-in ColorMunki charts**, made and measured on paper by
  soul-traveller. They replace the older ColorMunki charts of his, and are built
  for reading with a ruler: the margins keep the knobs under the instrument off
  the edge of the page, leave white paper to finish a strip on, and keep both the
  first and the last strip reachable. The helper markers are switched on, and at
  the ~10 mm patch width most of them use, the ruler goes four markers below the
  strip you are reading.

  Pick one under **Create Chart → Manual → Presets**, or from the magenta list
  button next to the GUIDED / MANUAL switch. There
  is a size for every job — 84 to 2,280 patches on A4, US Letter, A3 and A3+, in
  portrait and landscape. Most sizes come as a **Fast** and a **Slow Reading
  Speed** pair: same patches, but the fast one puts shorter strips on more sheets,
  because the ColorMunki reads a short strip more quickly. Three **Hand Held**
  charts use big 26 mm patches for reading without a ruler at all. Each chart
  prints the reason for every margin down its side, so the sheet explains itself.

  The colours are fixed, but the layout is not: change the paper, the margins or
  anything else and press **Generate Chart** to re-flow the same patches.

- **Ruler helper markers on the printed chart.** Short dashes along all four
  edges of the sheet, so you can lay a ruler against the paper and line your
  instrument up with the patches. One dash sits exactly at the centre of each
  patch and the next midway to its neighbour, evenly spaced all the way along —
  and they follow your patch spacers automatically, however you set them. Switch
  them on under the preview with **"Show helper markers"**, choose how far in
  from the edge they sit and how long they are, then press **Generate Chart**.
  The corners stay clear, and charts with six-sided patches grey the option out
  and say why.

- **A measurement progress bar in the preview header.** While you measure, the
  header fills in your accent colour and shows how far through the chart you
  are, so you can see progress without counting strips. Turn it off in
  **Preferences → Measurement** if you prefer the plain header.

- **Preferences → Sounds: "Wake the audio device before playing a sound".** Off
  by default. Turn it on if the first sound after a silence is too quiet or
  seems to start halfway through.

### Fixed

- **Measurement sounds work again.** An attempt to make the first sound louder
  could stop every sound instead — during a measurement, on the instrument
  button, and on the Play buttons in Preferences. ChromIQ no longer touches the
  audio device before playing, and the behaviour that caused it is now the
  optional setting above.

- **ArgyllCMS's own beeps play again**, alongside ChromIQ's sounds rather than
  instead of them. They are separate cues: the reader's beep tells you the
  instrument is ready for you to start, which none of ChromIQ's sounds covers.

- **Your Measure settings are saved when you press Start Measurement.** Anything
  you changed just before measuring — "Skip initial calibration", patch-by-patch,
  the tolerance, resume — was not being stored, so it reverted afterwards. Every
  control on that panel is now kept with its own run.

- **"Refine / resume existing measurement" no longer breaks a measurement when
  there is nothing to resume.** Ticking it on a run whose measurement is missing,
  empty or damaged made the measurement fail before the first patch. The tick is
  now honoured only when there really is a measurement behind it.

- **A chart with no measurement no longer claims its measurement belongs to a
  different chart**, and says plainly that it has not been measured yet.

- **"All strips read" waits until every patch really is read**, instead of
  appearing on a chart that is 97% measured, and the log says how many patches
  are still missing.

- **"n" during patch-by-patch reading moves to the next unread patch** instead of
  stopping on the one you are already on.

- **The ColorMunki's patch limit and the reading-speed guidance** now match what
  the instrument and the paper actually allow.

- **Loading a .ti1 in the patch editor** no longer adds more patches than the
  file contains.

- **A fixed seed reproduces the same chart** when a target is duplicated.

- **"Show helper markers" now follows the chart you load.** Opening a preset or a
  saved chart that uses the markers built them onto the sheet correctly, but left
  the tick box under the preview showing off. The tick box and the two distances
  now match whatever chart is loaded — and the two distance boxes are the same
  slim size as the margin boxes in Create Chart.

- **The live preview no longer replaces a chart you have just built.** With
  "Update the preview automatically" on, choosing a preset could show the right
  chart and then, a second later, replace it with one laid out the old way — the
  same patches, but narrower. A chart's own settings were not being filed against
  its run when it was built, so the run's previous settings loaded back over the
  screen and the preview redrew the sheet from those. Building a chart now saves
  its settings with its run straight away, and the preview follows the chart in
  front of you.

## v4.0.1

Fixes around the very first chart of a new project — found by Knut and
Sebastian testing side by side on one afternoon, all sharing a single root:
what you type before the first Generate had nowhere to live yet — together
with a group of measuring aids that were describing the chart slightly
inaccurately.

### Fixed

- **"Close to the limit" is only said when a strip really is close.** While you
  measure, the message under the chart preview tells you how your reading speed
  is doing. It was calling a strip "close to the limit" when it was as much as
  35% clear of it — so a ColorMunki strip read at 521 ms per patch was warned
  about even though the limit is 400 ms. How close is close enough to mention
  is now yours to choose, in **Preferences ▸ Measurement ▸ Close to the
  limit**, and it starts at 10%. At that setting the 521 ms strip in the report
  is simply called a good reading speed, which is what it was. Set it to 0% if
  you would rather only ever be told when a strip is genuinely too fast
  (reported by soul-traveller).

- **The reading-speed message now tells you the whole-strip time as well.**
  Milliseconds per patch is a hard thing to picture while you are holding an
  instrument. The message now also gives the figure you can actually feel — the
  seconds a whole strip should take — so instead of just "400 ms or more per
  patch" you get "400 ms or more per patch — 6.0 sec. or more per strip". If
  the window is narrow the message wraps onto another line and the area grows
  to fit it, rather than cutting the end off (reported by soul-traveller).

- **The ColorMunki gets more room at the top of the page.** The top margin
  ChromIQ warns below is now 33 mm for every paper size, instead of 30 mm. The
  reason is mechanical rather than optical: the two knobs on the underside of a
  ColorMunki catch on the edge of the sheet as you start a strip, so the
  instrument needs a little more paper in front of the first patch than the
  light path alone would suggest. If you had already set a margin of your own
  for a page size, your value is kept exactly as it is (reported by
  soul-traveller).

- **Loading a patch set tells you how many patches arrived.** The **Edit /
  Create Chart Patch Set** window now says, for example, "Loaded MyChart.ti1 —
  2002 patches", so you can check the number against the file you chose
  (reported by soul-traveller).

- **A chart keeps the patch set it was built from.** If you built a chart from
  a patch set of your own — one you made with the patch generators, edited in
  the Patch Set editor, or loaded from a file — and later pressed **Generate
  Chart** again, ChromIQ could quietly build a completely different chart with
  a fresh set of patches. It happened once the project had been closed and
  opened again, which is easy to do without thinking about it: the link between
  the chart and your patch set was only remembered while the app stayed open.
  This mattered most when the chart had already been printed, because the
  sheets on your desk then no longer matched the chart ChromIQ would measure
  them against, and nothing on screen said so. A run now keeps its own patch
  set, so generating again lays out the very same patches. Changing something
  that defines the patch set itself — the patch count, the grey steps, the
  white or black patches — still gives you a fresh chart, because that is what
  asking for different patches means. You can also see that your patches are
  protected: the **"Edit patch recipe (override preset)"** box is shown with
  the patch settings greyed out behind it, and you tick that box on the
  occasions when you do want a brand-new set of patches (reported by
  soul-traveller).

- **Loading a patch set no longer adds patches that are not there.** In **Edit /
  Create Chart Patch Set**, choosing **Load Patch Set…** and picking a `.ti1`
  file added more patches than the file contains — 2019 instead of 2002 for a
  typical chart. A `.ti1` file holds three tables, and only the first one is
  the patches to print; the two after it hold reference values that ArgyllCMS
  needs, such as the corners of the colour cube. Those were being read in as
  though they were patches. Only the patch table is loaded now (reported by
  soul-traveller).

- **The colour list handed to a print shop is no longer empty.** Every chart
  writes a `-colours.txt` file into its run's `exports` folder — a plain list
  of the chart's colours you can pass to a print shop or another program. That
  file was being written completely empty, for every chart, because of the same
  misreading of the three tables described above. It now contains the full list
  of colours again. Any file you exported before this will still be empty, so
  generate the chart again if you need one of them.

- **The measurement sounds are heard again.** Many of the short sounds went
  missing entirely — the tick for each patch, the thump for a patch that is
  off-colour, and ding, click, chime, buzz, bump and ding-hi — and longer ones
  could lose their opening, which is what stopped the bell sounding like a
  bell. The sound files were never at fault. On a Mac the sound hardware is
  allowed to go to sleep when nothing has been played for a while, and whatever
  wakes it up loses its own beginning while the hardware starts. A short sound
  can be over before the hardware is properly awake, so it is never heard at
  all. ChromIQ now wakes the sound hardware quietly in advance — when a
  measurement starts, and when you press **Play** in **Preferences ▸ Sounds** —
  so the sound you actually want to hear arrives into hardware that is already
  running. During a measurement the cues follow each other closely enough to
  keep it awake by themselves (reported by soul-traveller).

- **The instrument's own "ready" beep is back.** When you press the button on
  your instrument to start reading, it plays a short beep to tell you it is
  ready for you to move. That beep comes from ArgyllCMS rather than from
  ChromIQ's own sounds, which is why it does not appear in the list on
  **Preferences ▸ Sounds** — and it had gone quiet on macOS. It sounds again
  (reported by soul-traveller).

- **Three sounds start out better chosen.** A patch that reads off-colour now
  starts as **bump**, a finished measurement as **chime-long**, and a finished
  profile as **applause**. If you had already chosen your own sound for any of
  these, your choice is kept exactly as it is (chosen by soul-traveller).

- **The pointer ruler measures the chart you are looking at.** With "Show
  measurement coordinates on pointer" ticked, the readout used the Resolution
  setting rather than the resolution the chart on screen was actually made at.
  On a 200 dpi chart every reading came out at two thirds of the truth — an A4
  sheet's far corner read 140.0 × 198.3 mm instead of 210 × 297, and the ruler
  disagreed with the margins listed right below it. Both now read the page's
  own resolution, so they always agree, on any paper size and either
  orientation (reported by Knut).

- **The expected-vs-measured overlay sits exactly on its patches.** During a
  measurement the coloured split could leave a thin rim of the real patch
  showing along an edge. Four separate causes, all fixed: the patch boxes were
  rounded in a way that shifted them up and to the left; on a hexagonal
  SpectroScan chart the honeycomb offset was missing entirely; on a Retina
  screen an edge could land half a pixel off; and the strips were not always
  kept inside the page. The corrected patch rounding also makes the patch
  boxes in a scanner or camera target exact for rectangular charts. Scanner
  and camera work stays unavailable for hexagonal SpectroScan charts, as it
  always has been — a CHT recognition file cannot describe a hexagon, so
  those charts are measured with the SpectroScan itself.

- **The overlay legend keeps clear of the chart.** It could overlap the last
  row of patches, the edge spacer or the scan arrow, depending on the layout.
  On a ColorMunki chart with staggered strips it sat across the last patches
  of the lower strips: every second strip is offset down the page, and its
  recorded position did not include that offset. The strip highlight and the
  click-to-jump target on the Measure tab were off by the same amount on those
  charts, and are now exact.

- **"No spacers" now means bare paper.** Choosing no spacer still drew black
  bars between the patches and the strips; the gaps are left blank, as asked
  for.

- **Your run description survives the first Generate.** Typing a description
  for a brand-new project and pressing Generate Chart cleared the field and
  lost the text; it is now written into the freshly created run, exactly as
  it already was when adding a run to an existing project.

- **The project name is one value in Guided and Manual.** A name typed in
  Guided now appears in Manual immediately (and the other way round) — before,
  the two fields only agreed once a project existed, so a fresh start showed
  the name in one mode only.

- **The first chart of a new project keeps your settings.** After the first
  Generate, the screen could snap back to factory defaults — the instrument
  jumped from ColorMunki to i1Pro by itself, and a re-layout could redraw the
  chart with the wrong instrument's geometry, leaving the page half filled.
  A new project's first run is now born with the exact settings its chart was
  built from.

- **Save as Defaults no longer stores the project name.** Every other row on
  the tab is a preference; the name identifies a project — saving it seeded
  every future fresh start with an old project's name, one Generate away from
  building into it. The saved name from older versions is cleared too.

- **The app no longer crashes when an instrument keeps dropping off the USB
  bus.** Closing Read Single Patches now lets go of the measuring engine
  properly. Before, a session that ended by itself could report back a moment
  later, into a window that had already closed, and the app died outright
  (reported by Knut with a ColorMunki on a 2019 MacBook).

- **"No instrument found" now names the likeliest cause and offers the fix.**
  On some computers, older Macs in particular, the "Faster instrument
  connection" shortcut is what stops an instrument being seen at all. Both the
  measurement window and Read Single Patches now explain this and carry a
  **Turn off faster connection** button, so you do not have to go hunting
  through Preferences in the middle of a measurement; the text also says where
  the option lives (Preferences ▸ Measurement) for switching it back on. The
  option's own help text says when turning it off is the right move.

## v4.0.0

> **This entry covers everything that changed since v3.14.7, the last stable release** — 224 betas' worth of work, grouped so you can find what affects you instead of reading a diary. The individual beta histories remain in the repository.

**If you only read one paragraph:** ChromIQ 4.0 looks after your work — every
run keeps its own chart, measurement and settings, nothing you made is ever
deleted, and checking how good a finished profile really is has become a
guided, honest, repeatable workflow. Your existing projects are picked up
exactly as they are: ChromIQ migrates them in place the first time it opens
them, keeps every old file, and there is nothing you need to do first.

Two headlines in more detail. **ChromIQ now keeps track of your work for
you**: a profile run
holds its own chart, its own measurement, its own settings and its own
description; nothing you made is ever deleted, only archived; and every window
that could cost you something says exactly what it is about to do. And
**checking a finished profile is now a first-class workflow**: three clearly
explained ways to verify, honest statistics for each of them, and a
measurement report that keeps the whole dated history of a profile's health.

*(New words along the way — "gamut", "drift check", "judged as measured" —
each have a plain-language Dictionary entry: open the Welcome window's
"Dictionary and terminology" card. The card "Check a finished profile
(verification run)" walks the whole workflow step by step.)*

### New

**🎯 Verification, from start to finish:**

- **Three ways to check a profile, clearly told apart.** A chart built from
  the profile's own gamut (the everyday accuracy check), a chart printed
  through the profile (the strict whole-path check), and a sheet printed from
  your own application with the profile applied (the everyday-chain check).
  The Dictionary entry *"Which verification should I use? (the three ways)"*
  compares them, and the report records which way every sheet was made so
  they are never mixed silently.

- **A verification chart built from your profile's own gamut.** The **FROM
  PROFILE GAMUT** module on Create Chart asks the profile which colours it
  can actually print — from a fixed, published reference set — and builds the
  chart out of exactly those, so no patch is wasted on a colour that was
  never possible on this paper. White, black and evenly spaced grey steps
  take about one patch in eight — enough of a grey wedge to catch a
  drifting printer, without swallowing a small chart. Repeated checks of
  one profile always get the same colours, so this month's figures compare
  patch by patch with last month's. The chart already carries the profile, the Print Chart tab selects
  Raw for it by itself, and for a verification run with a built profile this
  module is the one Create Chart opens on.

- **A verification chart can be printed THROUGH its profile.** The Print
  Chart tab's **Colour** row chooses "Through the profile" (ChromIQ converts
  every patch itself — the printer's own colour management stays off, so
  nothing is ever converted twice) or "Raw — no profile". The choice, the
  profile file and the rendering intent are written into a print record
  beside the chart, and the report states them for every sheet.

- **Sheets ChromIQ did not print are asked about, once.** Measuring or
  importing a verification sheet that has no print record raises *"How was
  this sheet printed?"* — Raw / With colour management / Not sure (always
  safe, stores nothing). The answer is kept with that one measurement.

- **Import a measurement made in another program.** With **Run type** set to
  **Verification**, the Measure tab shows an **IMPORT** module (it exists
  only for verification runs): it files an i1Profiler (or any .ti3)
  measurement as a dated verification — converted, checked patch-for-patch
  against this run's chart, and stored exactly where a native measurement
  would go. Your original file is never touched.

- **The report judges every sheet by the fair yardstick.** A print that
  mapped white to the paper — through the profile with relative intent, or
  another application's colour management — is judged **relative to its own
  paper white**; everything else is judged **as measured — no white
  adjustment** (a way of comparing, not a rendering intent). The report says
  which was used, per sheet, and physical readings like paper white and
  deepest black always stay as measured.

- **Colour accuracy is split into within / beyond the profile's gamut.**
  Some design colours are simply not printable on a given paper; their
  distance describes the gamut, not a mistake of the profile. The report
  shows both groups — side-by-side columns in the detail chapters, row
  blocks in the Overview so dated columns stay comparable — and Pass/Fail
  judges the within-gamut figures. Every patch stays counted and visible.

- **Raw sheets get a drift figure instead of an unfair verdict.** A sheet
  printed raw is not expected to match the design, so it is never graded
  Pass/Fail against the profile thresholds. Instead the report compares it
  with your **previous raw check of the same chart** — print against print,
  patch by patch. The first raw check becomes the baseline; checks made with
  different charts are refused rather than mispaired.

- 📈 **The Measurement Report grew into the profile's health record.** It
  gathers every dated check of a run automatically, trends colour accuracy,
  paper white, darkest black and the cube corners over time, lets you
  untick individual runs, warns about mixed instruments and mixed printing
  methods, carries adjustable Pass thresholds, and remembers every option
  you set. **Save report as PDF** produces a print-sharp document (vector
  text, ~300 dpi charts) whose proposed folder always matches what the
  report covers — one dated check, one run's checks, or the whole profile.

**🧰 And the rest:**

- 🧭 **The run bar — one place that says what you are working on.** Above the
  tabs, on every tab: **Profile run**, **Run type** (Profiling,
  Verification — and Calibration, once its options are enabled in
  Preferences) and — for verifications — which dated check,
  each with its own ⓘ explanation. Beside them sit the run actions:
  duplicate a run, restore the chart a measurement was made with, and
  delete — with a window first that says exactly what would happen. The
  whole app follows the bar: Create Chart, Print, Measure and Build Profile
  always show the run it points at, and when no project is loaded the bar
  says so instead of guessing.

- 📦 **Ready-made Red River Paper charts.** Four built-in starting points in
  Create Chart carry Red River's own 2052-patch Standard Patch Set v25 —
  byte-identical to their published file — laid out and verified for i1Pro
  (A4 and Letter, with the clip-border record) and ColorMunki. The patch
  set is fixed so results stay comparable; every layout control (paper,
  margins, branding) stays yours to change.

- **Every setting belongs to the run you set it on.** Create Chart, Measure
  and Build Profile each remember their own settings per run — and per run
  type, verification included; switching run, opening a project or changing
  run type loads them, leaving a tab saves them — without a dialog. This
  holds before any chart exists, and a generated chart's own file records
  the complete recipe that made it, so returning to a run always shows the
  options its sheet was really built with. A brand-new run starts from the
  values of the run you were on — by design, so "make another run like this
  one, with one change" needs no preset.

- **Runs have descriptions.** "Matte paper, second attempt" appears in the
  run bar, the measurement report and on the printed chart
  (`{rundescription}`); verifications and the calibration have one too. The
  profile description writes itself from project, run and date — editable,
  or off. And the installed copy of a profile can be **named after its
  description** (a checkbox on Build Profile), so the profile picker in your
  editor reads like your own words.

- **Calibration is a run type.** Once **"Enable calibration options"** is
  ticked in Preferences, **Calibration** appears in the Run type list —
  choose it and the whole app follows: chart, measurement, `.cal` file and
  its description live in the project's `cal/` folder, shared by every run,
  and each profile run records which calibration it was built with — one
  run can keep an older calibration with "Include" while another applies
  the new one.

- 🔔 **Sounds during measurement** — a strip accepted, a patch misread, a
  session finished — so you can keep your eyes on the chart. **Preferences →
  Sounds** — pick a sound per event, or point ChromIQ at your own sounds.

- **A gentle warning when you swipe a strip too fast.** Every instrument
  takes a fixed number of readings per second, so a strip has a minimum
  time it needs — swipe faster and patches get too few readings, even when
  ArgyllCMS still accepts the strip. ChromIQ knows the pace for your
  instrument, shows a live verdict while you measure, and mentions it when
  a strip was read quicker than the minimum, so you can re-read it before
  it costs you accuracy — the strip reading times under the chart preview
  mark such a strip with an **✕**. Tune or switch it off under
  **Preferences → Measurement** ("Warn me when I read a strip too fast").

- 📖 **The "Getting started" help card was rebuilt**: a clickable chapter
  index, chapters that walk from first start to a finished profile, its own
  chapter on checking a finished profile (the three ways, and which to
  pick), and a plain-language overview of where your files are stored — in
  all twelve languages.

- 🌍 **Twelve languages, complete** — German, Spanish, French, Italian, Dutch,
  Portuguese, Swedish, Norwegian, Polish, Russian, Japanese and Chinese —
  every button, message, tooltip and help text.

- **Demo projects for learning and testing**, attached to this release as
  downloads:
  [ChromIQ-demo-projects.zip](https://github.com/itsab1989/ChromIQ/releases/download/v4.0.0/ChromIQ-demo-projects.zip)
  demonstrates the file-handling rules step by step (including projects in
  the old 3.13 layout, to watch the migration happen),
  [Demo-Report-Matrix.zip](https://github.com/itsab1989/ChromIQ/releases/download/v4.0.0/Demo-Report-Matrix.zip)
  holds thirteen documented Measurement Report cases with one ready-made
  PDF per case, and
  [ChromIQ-Switching-Demo.zip](https://github.com/itsab1989/ChromIQ/releases/download/v4.0.0/ChromIQ-Switching-Demo.zip)
  demonstrates the per-run settings rules with documented test cases.

- **Preferences → "Hide the log panel on every tab"**, for when the chart
  preview deserves the room. The full log is still written to disk.

### Changed

- **The ChromIQ layout engine is the default for new charts** — in Manual
  mode too, where printtarg stays one untick away (Guided has used the
  engine all along). A saved echo of the old off-default is migrated once;
  a choice you make yourself is never touched, and charts that exist keep
  the layout recipe recorded in their own file.

- **The chart-reading engine has left the Beta tab.** It and its
  companion options (patch flagging, calibration retries, faster
  connection, the misalignment warning) now live at the top of
  Preferences ▸ Measurement, and the engine no longer carries a beta
  label — only the profile engine is still experimental.

- **The measurement report explains its own limits.** *How to read this
  report* now says what the one ΔE figure bundles — the profile's
  conversion of each colour, the printer's behaviour on the day, the
  instrument's own small uncertainty — and points to Check & Refine ▸
  **Analyse Profile Quality** as the check that looks at the profile
  alone. It also says plainly what the figures are for: comparing a
  profile with itself over time, not ranking papers or printers against
  each other. The coverage line in Create Chart and the report's
  within-gamut note now carry percentages besides the counts.

- **Preferences links the ChromIQ website.** The "Created by" line above
  the buttons carries a **Website** link in the app's accent colour — one
  click to the showcase page.

- **The measurement report breathes, and its PDF prints the same
  everywhere.** A small gap under every section headline, after the intro
  lines, and between the four trend charts; each section starts on its own
  PDF page, and a table always keeps its headline beside it. Headline sizes
  are pinned, so a saved report renders identically wherever it is made.
  The report window opens a little wider, and the console warning about a
  missing "Sans-serif" font is gone.

- **The measurement model is consistent everywhere.** Replacing a chart,
  rebuilding one, measuring over an existing measurement, deleting a run —
  each has one window, one wording and one outcome, whichever tab you reach
  it from. The rules live in `docs/design/` and the app is tested against
  them.

- **Nothing is deleted, only archived.** Replaced measurements, regenerated
  charts, redone calibrations and replaced verification charts all move to a
  dated `old/` folder — and the windows say so before you commit.

- **Every measurement keeps a copy of the chart it was measured with**, saved
  the moment measuring starts — profile runs, dated verifications and the
  calibration alike — and **Restore Used Chart** puts it back. A dated
  verification is always judged against the chart *it* was measured with,
  even if the shared chart was replaced later.

- **File dialogs are ChromIQ's own everywhere** — with the sidebar shortcuts
  to your working folder — instead of the bare system dialogs.

- 🗂️ **Existing projects are migrated in place.** A project from 3.13 or an
  earlier 3.14 is reorganised into the new folder shape the first time it is
  opened — every old file kept, the plain-language folder guide ("Where are
  my files?" in the Welcome window) always current.

- **The interface holds still.** Buttons sit in the same place on every tab,
  the log panel ends on the same line shown or hidden — and can be dragged
  as large as the window allows — the run bar no longer shifts during
  start-up, and windows placed off-screen by the system are nudged back so
  their bottom row of buttons is always reachable.

- **The icons were drawn for the job.** Load Project and Load chart have
  their own recognisable icons, the Duplicate and Calibration actions got
  purpose-made marks, and the run bar's action marks were aligned optically
  — reviewed on screen, in light and dark mode, before being adopted.

- **The windows that ask what to do with a chart read like every other
  window** — explanation in plain text, buttons in a row, Cancel set apart,
  long project names shortened in the middle with the full name given in the
  text.

- **ChromIQ starts a little quicker** — the printer list is fetched when you
  first open Print Chart rather than while the window is being built.

### Fixed

Two hundred and twenty-four betas fixed far more than fits a list — the
per-beta histories in the repository carry the complete record. What users
met most sat in measuring and in chart handling, so those come first:

**While measuring:**

- **Pressing Esc during a measurement no longer throws your readings away.**
- **Patches no longer come back as "inconsistent" for no visible reason** —
  the tolerance sent to the instrument was stricter than the manufacturer's
  own default.
- **Several measurement windows never appeared at all** when the ChromIQ
  reading engine was in use — the abort confirmation, failure windows, and
  two that opened in silence. All reachable now, verified against a real
  instrument, and the sound tables for every window are written down as
  specification.
- **A resume no longer archives the measurement it resumes from**, a
  finished re-measurement of a whole chart announces its completion, and a
  good measurement is no longer called foreign while guided refinement
  loses its ticks.
- **The "this chart already has a measurement" window opens showing what
  the panel actually says** — its old answers could quietly switch an armed
  refinement off and turn the next read into a replacement.
- **"No instrument found" fired once per app run** instead of every
  attempt, and the abort window wording was reworked.
- **Text typed for a "New run" is kept**, and lands on the run you make.
- **The strip reading times sit exactly under their strips** — they used to
  drift right of their strips as the preview re-fitted; they are placed
  live at every paint now, and on a small window they split into two
  staggered rows so every time stays readable.

**Charts and previews:**

- **"This chart was made for a different instrument" could name the wrong
  instrument** — it compared your connected device against a setting rather
  than against the chart itself.
- **Restoring a calibration chart put back a completely different chart**,
  and a calibration restore redrew the selected run's chart.
- **The chart patch-set editor and the 3D patch view opened the run's
  chart, not the chart you had selected.**
- **The windows that ask what to do with a loaded chart were rebuilt** —
  explanation in plain text, buttons on one row, Cancel set apart, long
  project names shortened without clipping ("JSE AS BASE FOR A NEW
  PROFILE" is gone: windows widen to fit their buttons, everywhere).
- **The auto-update preview judged the wrong chart** after switching
  modules, and a switched-off option now looks switched off in both
  themes.
- **printtarg margins were applied in the wrong order** (top/right/bottom/
  left confusion) — charts now sit where the instrument minimums say.

**Reports, projects and the app around them:**

- **Checking for updates works again for stable versions.** The check used
  to fail with "No release tag found" whenever the newest releases were all
  betas; it now asks for the latest finished release directly.
- **The measurement report's PDF paginates cleanly** — headings stay with
  their tables, the trend legend never overlaps the graph, and charts print
  sharp instead of pixelated. The proposed save folder follows the
  four-location design again. The report window itself keeps its run list
  to five lines, its charts readable and its buttons on screen at every
  window size.
- **A damaged `meta.json` no longer stops a run remembering anything**, and
  runs write their metadata atomically.
- **Help texts tell the truth.** The verification help card described a
  colour-management print path the app deliberately prevents; the gamut
  check was described as a drift check; "as measured (absolute)" read like
  a rendering intent. All corrected — and every such correction is now
  guarded by a test.

### Internal

- The test suite no longer writes to your own ChromIQ preferences.
- `docs/design/` holds the agreed, binding specifications: the measurement
  model, the message catalogue, per-target settings, the measurement windows
  and their sounds, calibration as a run type, and verification printing;
  the suite fails when code and specification disagree.
- Two purpose-built demo generators (`scripts/make_demo_projects.py`,
  `scripts/make_report_demo.py`) build test projects entirely from the real
  Argyll pipeline, and on-screen drivers verify the app against them —
  54 automated expectations for the Measurement Report alone.
