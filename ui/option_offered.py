"""Is an option OFFERED, whether or not it can be seen right now?

Two different questions, and Qt's `isVisible()` answers only the second:

* **offered**: the option belongs to what is loaded (there is a measurement to continue, this reader can do it). Its tick counts.
* **seen right now**: it is on the screen at this moment. While a measurement runs, the box of the Measure tab
  (`ui/reading_box.py`) covers every option, and another tab may be in front; the tick counts all the same.

Whoever wants to read or set a tick asks `is_offered`. `isVisible()` is for placing things on the screen only.
(30 Dec 2026: "Continue Measurement" was lost after every stop, and a shrunken measurement was no longer put back,
because both asked `isVisible()` with the box up.)
"""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QStackedWidget


def is_offered(option) -> bool:
    """Neither *option* nor a group around it was taken away, up to the page of the module it stands on.

    The page itself is not asked: which module is in use is the caller's question (`_current_mode`), and the pages
    are what the box covers. A group that was only never shown yet is not taken away."""
    if option is None or option.isHidden():
        return False
    around = option.parentWidget()
    while around is not None and not around.isWindow() and not isinstance(around.parentWidget(), QStackedWidget):
        if (around.testAttribute(Qt.WidgetAttribute.WA_WState_ExplicitShowHide)
                and around.testAttribute(Qt.WidgetAttribute.WA_WState_Hidden)):
            return False
        around = around.parentWidget()
    return True
