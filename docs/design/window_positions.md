# Where a window opens

> **These specifications are binding.** They must be consulted before changing
> code in the area they cover, and a fault that contradicts one is reported and
> approved before it is implemented: the specification may be the part that
> needs to change.

Requested by Basti, 2026-12-22, for 4.3.120: *"yes fix the window positions in
4.3.120"*.

## ⏳ Awaiting confirmation: the rule

**Confirmed by:** *nobody yet.*

1. Every window opens centred on the ChromIQ main window. It is moved only as
   far as needed to lie completely on the screen the main window is on, second
   monitor included. A window larger than that screen keeps its title bar on it.
2. A window that another ChromIQ window opens (a question over Preferences, for
   example) is centred on that window. One that has no window of its own to
   belong to is centred on the main window.
3. The place is worked out for the size the window really has. A window that
   takes its size while it is being shown is centred again after that.
4. This happens once, when it opens. A window the person has moved stays where
   it was put, also when it grows. A window that grows later, at the press of a
   button in it, stays completely on its screen: "Show 3D preview" in "Add
   patches" and "New patch set" widens the window about its middle and moves it
   in at the edge; others grow where they stand.
   "Hide 3D preview" gives the window back the middle it had before, while nobody has
   moved it in between, and "Add patches" is seen only once it has its full height
   (4.3.122).
5. No window is raised or given the keyboard in order to place it.
6. File dialogs and the sheets of macOS are placed by the system.

Exceptions:

| window | where | why |
|---|---|---|
| the i1iO table's pop-ups (`TablePopup`) | beside the chart preview, over the left column; where the person last dragged one | the person looks at the preview while answering |
| …of these, the aiming pages (since 4.3.119, issue 129) | where the ringed target stays free, then the least of the sheet is covered, nearest to the target (`_place_aim_popup`; `i1io_table_support.md`, "Where it opens"); where the person last dragged one | the person aims at the target the preview shows |

No other window remembers where it was dragged.

**In code:** `ui/window_place.py`: `open_centred`, for windows that size
themselves in `showEvent`; `grow_about` and `keep_on_screen`, for windows that
grow while they are open. Every other window is centred by Qt. Nothing may move
a window before it is shown: Qt then takes it for placed by the person and does
not centre it at all.

**Test:** `tests/test_every_window_opens_centred.py`.

* Every window CLASS of `ui/` is opened over a main window that is not in the
  middle of the screen, on a simulated second screen, and partly off a corner.
  A new class that breaks the rule turns the test red; the ones it does not
  open are listed with their reasons in
  `tests/helpers/window_place_exceptions.py`.
* Of the windows built INSIDE A METHOD (about 200) the test opens a sample of
  nine from the Measure, Build and Check tabs. For all of them, new ones
  included, it checks the source: no function moves the window it builds, and
  one that resizes it while it is open places it again.
* Not caught by the source check: a window made by a helper method or handed to
  one that moves or grows it; one made with `:=`; a window whose class is not
  called ...Dialog or ...MessageBox (a plain QWidget, a pop-up); a
  `setMinimumHeight` or `setMinimumWidth` that makes an open window grow; words
  or controls added to an open window.
* Watching every window the whole suite shows was looked at and not built: the suite's screen
  is 800 x 800 and most of its tests have no main window, so there is no
  place to compare with.

## ⏳ Awaiting confirmation: the two groups of the Measure tab that scroll in a small window

**Confirmed by:** *nobody yet.*

"Presets" and "Live preview" stand at their full height where there is room and
scroll where there is not (4.3.120; before, their rows were drawn over each
other). There the mouse wheel scrolls and never changes a selection box or a
number field; an open list keeps the wheel. The fade at an edge is never taller
than what is hidden behind it. In code: `YieldingGroup` and `FadeScrollArea` in
`ui/fade_scroll.py`. Test:
`tests/test_the_live_preview_group_keeps_its_rows.py`.

## Confirmed behaviour: the windows of a measurement by hand

**Confirmed by:** Basti, 2026-12-22.

These windows follow the rule above, so on a small main window they cover part
of the chart preview, the highlighted strip included. For four of them the
person may have to look at that strip while the window is open: "How to measure"
and "Patch not read" of the CR30, "Strip Read Failed" and "Wrong Strip Read".
Asked whether these should open beside the preview like the table's pop-ups,
Basti decided: *"leave it as it is"*. They are not moved.
