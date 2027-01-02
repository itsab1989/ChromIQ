"""The small driver program for Windows on ARM (`usb_driver_app/`): it uses ChromIQ's own core, says
the truth about every state, and offers a change only where the core allows one."""
from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import pytest

from core import usb_signed_driver as signed
from core.usb_driver_installer import KNOWN_COLORIMETERS, InstallAttempt as A
from core.usb_signed_driver import Ending as E, Look
from tests.test_signed_usb_driver import ARGYLL, NEW, OLD, PACK, FakeWindows, node

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("usb_driver_app_main",
                                               ROOT / "usb_driver_app" / "main.py")
app = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(app)

STUDIO = ("0765", "6008")


def labels(page):
    return [text for _, text in page.buttons]


def test_it_needs_nothing_but_the_core():
    """No Qt, no settings, no numpy: that is what keeps it small, and usable without ChromIQ."""
    code = ("import sys; sys.path.insert(0, 'usb_driver_app'); import main; "
            "import core.usb_driver_installer, core.usb_library, core.ch34x_driver, "
            "core.usb_driver_report; "
            "print([m for m in sys.modules if m.split('.')[0] in "
            "('PyQt6', 'numpy', 'yaml', 'PIL', 'ui', 'workflow') or m == 'core.settings'])")
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True,
                         encoding="utf-8", timeout=300)
    assert out.stdout.strip() == "[]", out.stdout + out.stderr


def test_it_works_without_the_modules_its_bundle_leaves_out():
    """`machine_is_arm64` answers False when one of its modules cannot be loaded: without ssl the
    built program called every computer the wrong one (seen in the VM, 31 December 2026)."""
    spec = (ROOT / "usb_driver_app" / "usb_driver_app.spec").read_text(encoding="utf-8")
    names = re.findall(r"'([\w.]+)'", spec[spec.index("excludes=["):spec.index("left = [")])
    assert {"ssl", "_hashlib", "certifi"} <= set(names)
    code = (f"import sys; sys.modules.update(dict.fromkeys({names!r})); "
            "sys.path.insert(0, 'usb_driver_app'); import main; "
            "import core.usb_driver_installer, core.usb_library, core.ch34x_driver, "
            "core.usb_driver_report; from core import usb_signed_driver as s; "
            "print(repr(s.package_problem(s.package_dir())))")
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True,
                         encoding="utf-8", timeout=300)
    assert out.stdout.strip() == "''", out.stdout + out.stderr


def test_the_list_is_what_argyllcms_reads_and_is_connected():
    win = FakeWindows(node(), node(ids=("16d0", "0fd9")),
                      node(ids=("0971", "2000"), present=False))
    found = signed.instruments(win)
    assert [(f.vid, f.pid) for f in found] == [STUDIO]
    assert found[0].name == KNOWN_COLORIMETERS[STUDIO]
    assert found[0].look.ending is E.READY


def test_install_is_offered_only_where_the_core_says_ready():
    for ending in E:
        page = app.overview([signed.Found(*STUDIO, "i1 Studio", Look(ending))])
        assert ("Install driver" in labels(page)) == (ending is E.READY), ending
        assert page.text and "Remove driver" not in labels(page)      # it has no signed driver
        assert labels(page)[-1] == "Check again"


def test_remove_is_offered_only_for_the_signed_driver():
    win = FakeWindows(node(service="libusb0", inf=NEW.inf, problem=0), installed=[NEW])
    page = app.overview(signed.instruments(win))
    assert labels(page) == ["Remove driver", "Check again"]
    win = FakeWindows(node(service="libusb0", inf=ARGYLL.inf, problem=0), installed=[ARGYLL])
    assert labels(app.overview(signed.instruments(win))) == ["Check again"]


@pytest.mark.parametrize("installed", [[OLD], [OLD, NEW]])
def test_who_has_the_driver_of_the_first_version_may_keep_it(installed):
    """1.5.0.0, alone or beside 1.5.0.1: it is the signed driver, and nobody has to update."""
    win = FakeWindows(node(service="libusb0", inf=OLD.inf, problem=0), installed=installed)
    page = app.overview(signed.instruments(win))
    assert labels(page) == ["Install driver", "Remove driver", "Check again"]
    assert "driver installed, an older version" in page.head
    assert "If it works, you do not have to do anything" in page.text
    assert signed.remove(*STUDIO, win) == (E.DONE, 0) and win.installed == installed


def test_its_notice_and_its_page_name_the_package_it_carries():
    notice = (ROOT / "usb_driver_app" / "NOTICE.txt").read_text(encoding="utf-8")
    page = (ROOT / app.PAGE.split("/blob/master/")[1]).read_text(encoding="utf-8")
    for text in (notice, page):
        assert f"libusb-win32 {PACK.version}" in text
        assert f"releases/tag/release_{PACK.version}" in text


def test_remove_is_not_offered_when_the_driver_could_not_come_back():
    has = node(service="libusb0", inf=NEW.inf, problem=0)
    newer = NEW._replace(inf="oem20.inf", hash="d" * 64, version="1.6.0.0")
    for there, why in ((ARGYLL, "another driver with the same name, libusb0 (ArgyllCMS)"),
                       (newer, "a newer version of this driver")):
        page = app.overview(signed.instruments(FakeWindows(has, installed=[NEW, there])))
        assert labels(page) == ["Check again"]
        assert why in page.text and "You can use it with ArgyllCMS" in page.text


def test_it_says_which_version_a_real_instrument_was_tested_with():
    text = app.explain("i1 Studio", Look(E.READY))
    assert f"before this one ({OLD.version}), and version {PACK.version} with simulated" in text


def test_another_instrument_that_moves_too_is_named():
    assert "Another instrument" in app.explain("i1 Studio", Look(E.READY, moves=True))
    assert "Another instrument" not in app.explain("i1 Studio", Look(E.READY))


def test_two_instruments_are_listed_and_each_has_its_own_words():
    found = [signed.Found("0765", "6008", "One", Look(E.READY)),
             signed.Found("0971", "2000", "Two", Look(E.OTHER_DRIVER, other="winusb.inf"))]
    first, second = app.overview(found, 0), app.overview(found, 1)
    assert len(first.choices) == len(second.choices) == 2
    assert "Install driver" in labels(first) and "Install driver" not in labels(second)
    assert "winusb.inf" in second.text
    assert app.overview([]).buttons == ((app.AGAIN, "Check again"),)


@pytest.mark.parametrize("ending", [None, *E])
def test_every_ending_has_an_honest_window(ending):
    page = app.result(app.INSTALL, ending, 0xE0000243, A.FAILED)
    unsure = ending in (None, E.UNEXPECTED, E.FAILED_NOT_RESTORED)
    assert ("cannot say for sure" in page.text) == unsure
    assert (page.head == "It worked") == (ending in (E.DONE, E.ALREADY))
    if page.head == "That did not work" and ending is not None:
        assert "0xE0000243" in page.text


def test_no_at_the_permission_window_changes_nothing():
    for attempt in (A.CANCELLED_AT_PROMPT, A.ELEVATION_REFUSED, A.ELEVATION_FAILED):
        assert app.result(app.REMOVE, None, 0, attempt).head == "Nothing was changed"


def _drive(win, presses, act):
    """Run `main` with *presses* as the answers of the windows; returns the pages shown."""
    pages, presses = [], list(presses)

    def show(page, chosen=0, work=None):
        pages.append(page)
        if work is not None:
            work()
            return app.CLOSE, 0
        return presses.pop(0), chosen
    code = app.main(show=show, act=act, windows=lambda: win)
    return pages, code


def test_install_waits_says_how_it_ended_and_looks_again():
    asked = []

    def act(action, vid, pid):
        asked.append((action, vid, pid))
        return app.result(action, E.DONE)
    pages, code = _drive(FakeWindows(node()), [app.INSTALL, app.AGAIN, app.CLOSE], act)
    assert asked == [(app.INSTALL, *STUDIO)] and code == 0
    assert [p.head for p in pages][1:3] == ["The driver is being installed", "It worked"]


def test_when_our_own_half_breaks_the_window_says_so():
    def show(page, chosen=0, work=None):
        shown.append(page)
        return (app.CLOSE, 0) if work or len(shown) > 1 else (app.INSTALL, 0)
    shown = []
    app.main(show=show, act=None, windows=lambda: FakeWindows(node()))
    assert "cannot say for sure" in shown[-1].text


def test_another_computer_is_refused_and_nothing_is_offered():
    win = FakeWindows(node(), fits=False)
    pages, code = _drive(win, [app.CLOSE], None)
    assert pages == [app.NOT_HERE] and code == 1 and not app.NOT_HERE.buttons


def test_remove_takes_only_the_signed_driver_away():
    win = FakeWindows(node(service="libusb0", inf=NEW.inf, problem=0), installed=[NEW])
    assert signed.remove(*STUDIO, win) == (E.DONE, 0)
    other = FakeWindows(node(service="libusb0", inf=ARGYLL.inf, problem=0), installed=[ARGYLL])
    before = list(other.usb_nodes())
    assert signed.remove(*STUDIO, other)[0] is E.NOTHING_TO_REMOVE
    assert other.usb_nodes() == before


def test_the_program_does_not_pretend_to_be_somebody_elses():
    assert "Not made or checked by the authors of ArgyllCMS" in app.FOOTER
    assert "argyll" not in app.TITLE.lower() and "displaycal" not in app.TITLE.lower()
    spec = (ROOT / "usb_driver_app" / "usb_driver_app.spec").read_text(encoding="utf-8")
    for name in ("COPYING_GPL", "COPYING_LGPL", "AUTHORS", "NOTICE.txt", "'LICENSE'",
                 "Python-LICENSE.txt"):
        assert name in spec
    notice = (ROOT / "usb_driver_app" / "NOTICE.txt").read_text(encoding="utf-8")
    assert "Copyright 2012 Graeme W. Gill" in notice and "Permission is hereby granted" in notice


def test_the_help_page_it_links_to_exists():
    path = app.PAGE.split("/blob/master/")[1]
    assert (ROOT / path).is_file()


def test_the_window_is_sharp_at_every_scaling():
    """Without the declaration in the manifest Windows enlarges the finished picture: blurry."""
    import xml.etree.ElementTree as ET
    root = ET.parse(ROOT / "usb_driver_app" / "app.manifest").getroot()
    values = {e.tag.split("}")[1]: (e.text or "").strip() for e in root.iter()}
    assert values["dpiAwareness"].startswith("PerMonitorV2") and values["dpiAware"] == "true/pm"
    parts = [e.attrib for e in root.iter() if e.tag.endswith("assemblyIdentity")]
    assert any(a["name"] == "Microsoft.Windows.Common-Controls" and a["version"] == "6.0.0.0"
               for a in parts)                       # the window itself needs it
    levels = [e.get("level") for e in root.iter() if e.tag.endswith("requestedExecutionLevel")]
    assert levels == ["asInvoker"]                   # administrator only for the one step
    spec = (ROOT / "usb_driver_app" / "usb_driver_app.spec").read_text(encoding="utf-8")
    assert "app.manifest" in spec


def test_the_blue_window_is_announced_only_for_a_downloaded_copy(monkeypatch):
    look = Look(E.READY)
    assert "blue window" not in app.explain("i1 Studio", look)
    monkeypatch.setattr(signed, "program_marked_as_downloaded", lambda: True)
    assert "Run anyway" in app.explain("i1 Studio", look)


def test_the_release_builds_it_for_arm64_only_and_never_in_a_dry_run():
    import yaml
    text = (ROOT / ".github" / "workflows" / "build-windows.yml").read_text(encoding="utf-8")
    steps = yaml.safe_load(text)["jobs"]["build"]["steps"]
    ours = [s for s in steps if "USB driver program" in s.get("name", "")]
    assert [s["name"].split()[0] for s in ours] == ["Build", "Package", "Upload", "Keep", "Say"]
    assert all("matrix.arch == 'arm64'" in s["if"] for s in ours)
    assert "!inputs.dry_run" in ours[2]["if"] and "--check" in ours[0]["run"]
    names = [s.get("name", "") for s in steps]
    # after ChromIQ's own file, and unable to fail the job: ChromIQ's download comes first
    assert names.index("Upload ZIP to release") < names.index(ours[0]["name"])
    assert steps[-5:] == ours and all(s["continue-on-error"] is True for s in ours)
    assert "::error::" in ours[4]["run"]
    # a dry run keeps the file with its own run only, never on a release
    keep = ours[3]
    assert "inputs.dry_run" in keep["if"] and "!inputs.dry_run" not in keep["if"]
    assert "run" not in keep and keep["uses"].startswith("actions/upload-artifact@")
    # the download statistics count a name with "windows" as a download of ChromIQ
    assert all("instruments-windows" not in s.get("run", "").lower() for s in ours)
    # one folder in the ZIP: loose files in Downloads would load the DLLs that lie there
    assert "-Path dist\\USB-driver-for-instruments -DestinationPath" in ours[1]["run"]
    compile(ours[0]["run"], "step", "exec")


def test_the_structures_of_the_window_have_the_sizes_of_64_bit_windows():
    import ctypes
    assert (ctypes.sizeof(app._Button), ctypes.sizeof(app._Config)) == (12, 160)


def test_no_em_dash_in_its_words():
    assert "\u2014" not in (ROOT / "usb_driver_app" / "main.py").read_text(encoding="utf-8")
