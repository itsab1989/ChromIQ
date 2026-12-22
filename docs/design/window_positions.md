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
   it was put, also when it grows.
5. No window is raised or given the keyboard in order to place it.
6. File dialogs and the sheets of macOS are placed by the system.

Exceptions:

| window | where | why |
|---|---|---|
| the i1iO table's pop-ups (`TablePopup`) | beside the chart preview, over the left column; where the person last dragged one | the person looks at the preview while answering |

No other window remembers where it was dragged.

**In code:** `ui/window_place.py` (`open_centred`, for windows that size
themselves in `showEvent`); every other window is centred by Qt. Nothing may
move a window before it is shown: Qt then takes it for placed by the person and
does not centre it at all.

**Test:** `tests/test_every_window_opens_centred.py` opens every window class of
`ui/` over a main window that is not in the middle of the screen. A new window
that breaks the rule turns it red; the ones it does not open are listed with
their reasons in `tests/helpers/window_place_exceptions.py`.

## ⏳ Awaiting confirmation: open question, the windows of a measurement by hand

**Confirmed by:** *nobody yet.*

These windows follow the rule above, so on a small main window they cover part
of the chart preview, the highlighted strip included. For four of them the
person may have to look at that strip while the window is open: "How to measure"
and "Patch not read" of the CR30, "Strip Read Failed" and "Wrong Strip Read".
Whether these open beside the preview like the table's pop-ups is not decided;
they were not moved.
