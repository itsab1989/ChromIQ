"""The Windows-only paragraph every "No measuring instrument was found" window ends with.

Issue #225 (2026-12-17): a Windows user's i1Pro 2 worked in i1Profiler while
ChromIQ said no instrument was found. On Windows ArgyllCMS reads the i1Pro
family, the ColorMunki and the i1Studio only through its own USB driver, never
through the manufacturer's, and the button that checks and installs it lives in
Preferences ▸ General ▸ ArgyllCMS Binaries. The text is §M's
M-NO-INSTRUMENT-WINDOWS-DRIVER; the labels in it are the labels' own translations,
so the sentence always names what is on screen.

On every other platform :func:`no_instrument_driver_paragraph` returns "" and
:func:`with_windows_driver_hint` returns its text unchanged, so those windows
stay byte-identical (``tests/test_4414_windows_driver_hint.py``).
"""
from __future__ import annotations

import sys

from core.i18n import tr


def no_instrument_driver_paragraph(platform: "str | None" = None) -> str:
    """The paragraph, translated and filled, on Windows; "" anywhere else."""
    if (sys.platform if platform is None else platform) != "win32":
        return ""
    from ui.dialogs.settings_dialog import _in_prose
    from workflow.measurement_messages import M_NO_INSTRUMENT_WINDOWS_DRIVER
    where = " ▸ ".join((tr("Preferences"), tr("General"),
                        tr("ArgyllCMS Binaries")))
    # NOT `Message.render`: that notes the message as the newest one shown, and
    # `core.question_log.message_id_of` names a window by the newest rendered
    # message whose text it holds, so every no-instrument window would be logged
    # under this paragraph's id instead of its own (review of #225, item 1).
    return tr(M_NO_INSTRUMENT_WINDOWS_DRIVER.body).format(
        where=where, button=_in_prose(tr("Instrument drivers…")))


def with_windows_driver_hint(text: str, platform: "str | None" = None) -> str:
    """*text* with the paragraph after it on Windows; *text* itself elsewhere."""
    extra = no_instrument_driver_paragraph(platform)
    return f"{text}\n\n{extra}" if extra else text


def old_usb_driver_paragraph(platform: "str | None" = None, advised=None,
                             model: "str | None" = None) -> str:
    """Issue 226: §M's M-STRIP-FAILED-OLD-USB-DRIVER, translated and filled, when a strip read
    timed out on Windows, the instrument that timed out (*model*, the engine's name for it) is
    bound to libusb-win32, and its libusb0.sys is a version with the issue 77 hang
    (`core.usb_driver_report.instrument_driver_advised`); "" otherwise.

    *advised* is ``driver_update_advised_now`` (a test passes its own), called with *model*.
    Never raises: anything that cannot be read gives no paragraph."""
    if (sys.platform if platform is None else platform) != "win32":
        return ""
    try:
        if advised is None:
            from core.usb_driver_report import driver_update_advised_now as advised
        ok, driver = advised(model)
        if not ok:
            return ""
        from ui.dialogs.settings_dialog import _in_prose, _label_reinstall_driver
        from workflow.measurement_messages import M_STRIP_FAILED_OLD_USB_DRIVER
        from core.logger import get_logger
        get_logger(__name__).info(
            "Strip Read Failed: the USB driver update is advised (%s)", driver.words())
        where = " ▸ ".join((tr("Preferences"), tr("General"),
                            tr("ArgyllCMS Binaries")))
        # NOT `Message.render`, for the reason given in no_instrument_driver_paragraph
        return tr(M_STRIP_FAILED_OLD_USB_DRIVER.body).format(
            version=driver.version, where=where,
            button=_in_prose(tr("Instrument drivers…")),
            reinstall=_in_prose(_label_reinstall_driver()))
    except Exception:      # noqa: BLE001 - advice never blocks the window
        return ""
