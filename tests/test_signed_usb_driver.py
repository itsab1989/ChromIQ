"""Windows on ARM: the Microsoft-signed libusb0 driver (core/usb_signed_driver.py).

Windows itself is played by `FakeWindows`; what it does was measured with a real i1Studio in a
Windows 11 ARM64 virtual machine on 31 December 2026. Every refusal of the reviewed reference
script has its case here."""
from __future__ import annotations

import inspect
import ast
import hashlib
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import core.usb_driver_installer as inst
import core.usb_library as ul
import core.usb_signed_driver as sd
from core.usb_driver_installer import ArmWay, InstallAttempt as A
from core.usb_signed_driver import Ending as E, Installed, Node, User

ROOT = Path(__file__).resolve().parent.parent
PACK = sd.APPROVED_PACKAGES[0]
NEW = Installed("oem12.inf", PACK.inf_hash, "libusb-win32", PACK.version, True)
#: what ChromIQ 4.3.144 to 4.3.148 and the first standalone program installed
BEFORE = sd.APPROVED_PACKAGES[1]
OLD = Installed("oem6.inf", BEFORE.inf_hash, "libusb-win32", BEFORE.version, True)
OLDER = Installed("oem5.inf", "a" * 64, "libusb-win32", "1.4.0.2", True)
OURS_OLD = Installed("oem7.inf", "b" * 64, "libusb-win32", "1.4.0.2", False)     # self-signed
ARGYLL = Installed("oem8.inf", "c" * 64, "ArgyllCMS", "1.2.6.0", False)
STUDIO = ("0765", "6008")
DEVICE = inst.UsbDevice(*STUDIO, "X-Rite i1 Studio", False)


def node(service="", inf="", problem=28, present=True, ids=STUDIO, tail="1"):
    return Node(f"USB\\VID_{ids[0]}&PID_{ids[1]}\\{tail}", *ids, service, inf, "", problem, present)


class FakeWindows:
    """The computer: its nodes, its packages, and what goes wrong (*fail*)."""

    def __init__(self, *nodes, installed=(), admin=True, fits=True, fail=(), file=("", ""),
                 users=()):
        self.nodes, self.installed = list(nodes), list(installed)
        self.admin, self._fits, self.fail, self.file = admin, fits, set(fail), file
        self.changed, self.calls, self.users = False, [], list(users)

    def fits(self):
        return self._fits

    def is_admin(self):
        return self.admin

    def sleep(self, _s):
        pass

    def usb_nodes(self):
        return list(self.nodes)

    def libusb0_packages(self):
        return list(self.installed)

    def libusb0_users(self):
        return [User(n.instance, n.inf) for n in self.nodes if n.service == "libusb0"] + self.users

    def service_file(self):
        return self.file

    def add_package(self, files, signer):
        self.calls.append("add")
        assert set(files) == set(PACK.files) and signer == sd.SIGNER
        if "signature" in self.fail:
            return "the signature is not Microsoft's"
        if "add" in self.fail:
            raise sd.WindowsError_("add", 0xE0000243)
        self.installed.append(NEW)
        return ""

    def _set(self, instance, **kw):
        self.nodes = [n._replace(**kw) if n.instance == instance else n for n in self.nodes]

    def assign(self, instance, oem):
        self.calls.append(f"assign {oem}")
        self.changed = False
        if "early" in self.fail:
            raise sd.WindowsError_("open device", 5)
        self.changed = True
        if oem == NEW.inf:
            if "restart" in self.fail:
                return True
            if "late" in self.fail:
                self._set(instance, service="", inf="", problem=28)
                raise sd.WindowsError_("install", 0xE0000247)
            if "dead" in self.fail:
                self._set(instance, service="libusb0", inf=oem, problem=10)
                return False
        self._set(instance, service="libusb0", inf=oem, problem=0)
        return False

    def no_driver(self, instance):
        self.calls.append("no driver")
        if "back" in self.fail:
            raise sd.WindowsError_("remove", 5)
        self._set(instance, service="", inf="", problem=28)
        return False


def go(win):
    return sd.assign(*STUDIO, win, sd.package_dir())


# ---- the package ------------------------------------------------------------------------

def test_the_package_in_the_repository_is_exactly_the_approved_one():
    folder = ROOT / sd.PACKAGES_FOLDER / PACK.version
    have = {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob("*") if p.is_file()}
    assert have == PACK.files      # nothing missing, nothing more
    assert sd.package_problem(folder, PACK) == ""
    # only the package that is installed lies here: the older ones are known by their hashes
    assert [p.name for p in folder.parent.iterdir() if p.is_dir()] == [PACK.version]
    assert (PACK.version, BEFORE.version) == ("1.5.0.1", "1.5.0.0")
    versions = [sd._version(p.version) for p in sd.APPROVED_PACKAGES]
    assert versions == sorted(versions, reverse=True)
    assert "vendor/libusb-win32-signed/** -text" in (ROOT / ".gitattributes").read_text(encoding="utf-8")


def test_only_the_windows_build_carries_it_and_checks_it():
    specs = {p.name: p.read_text(encoding="utf-8") for p in ROOT.glob("*.spec")}
    assert [n for n, t in specs.items() if "usb_signed_driver" in t] == ["ChromIQWin.spec"]
    win = specs["ChromIQWin.spec"]
    assert "*_signed_driver_datas," in win and "package_problem" in win and "upx=True" not in win
    # its own lines, run as PyInstaller runs them
    part = win[win.index("sys.path.insert(0, os.path.dirname"):win.index("\na = Analysis(")]
    assert "\nimport sys\n" in win and "\nimport os\n" in win
    import os
    ns = {"os": os, "sys": SimpleNamespace(path=[]), "SPEC": str(ROOT / "ChromIQWin.spec")}
    exec(part, ns)
    base = f"{sd.PACKAGES_FOLDER}/{PACK.version}"
    assert sorted((Path(src).name, dst) for src, dst in ns["_signed_driver_datas"]) == [
        ("libusb0.cat", base), ("libusb0.dll", base + "/arm64"), ("libusb0.inf", base),
        ("libusb0.sys", base + "/arm64")]
    assert "package_problem(package_dir())" in (ROOT / "core/selftest.py").read_text(encoding="utf-8")
    notices = (ROOT / "THIRD-PARTY-NOTICES.md").read_text(encoding="utf-8")
    assert f"libusb-win32/releases/tag/release_{PACK.version}" in notices


def test_a_changed_or_missing_file_is_noticed(tmp_path):
    for rel in PACK.files:
        (tmp_path / rel).parent.mkdir(exist_ok=True)
        (tmp_path / rel).write_bytes((sd.package_dir() / rel).read_bytes())
    assert sd.package_problem(tmp_path) == ""
    (tmp_path / "arm64/libusb0.sys").write_bytes(b"MZ")
    assert "arm64/libusb0.sys" in sd.package_problem(tmp_path)
    (tmp_path / "libusb0.cat").unlink()
    assert sd.package_problem(tmp_path)


def test_the_real_inf_is_read_as_the_official_package():
    data = (sd.package_dir() / "libusb0.inf").read_bytes()
    assert sd.describe_inf("oem1.inf", data, sd.SIGNER) == Installed(
        "oem1.inf", PACK.inf_hash, "libusb-win32", PACK.version, True)
    for signer in (None, "USB\\VID_0765&PID_6008 (libwdi autogenerated)"):
        assert not sd.describe_inf("oem1.inf", data, signer).official


def test_other_packages_are_recognised():
    inf = ('[Version]\nProvider = %V%\nDriverVer = 01/01/2020, 1.2.6.0\n[S.Services]\n'
           'AddService = libusb0, 0x2, x\n[Strings]\nV = "ArgyllCMS"\n')
    for data in (inf.encode(), inf.replace("\n", "\r\n").encode("utf-16")):
        got = sd.describe_inf("oem2.inf", data, None)
        assert (got.provider, got.version, got.official) == ("ArgyllCMS", "1.2.6.0", False)
    assert sd.describe_inf("oem3.inf", b"AddService = WinUSB, 0x2, x\n", None) is None


# ---- looking ----------------------------------------------------------------------------

@pytest.mark.parametrize("win, want, other", [
    (FakeWindows(node()), E.READY, ""),
    (FakeWindows(node(), installed=[NEW]), E.READY, ""),
    (FakeWindows(node("libusb0", "oem5.inf", 0), installed=[OLDER]), E.READY, ""),
    (FakeWindows(node("libusb0", "oem12.inf", 0), installed=[NEW]), E.ALREADY, ""),
    # the package of 4.3.144 to 4.3.148: on the instrument, only in Windows, and beside the new one
    (FakeWindows(node("libusb0", "oem6.inf", 0), installed=[OLD]), E.READY, ""),
    (FakeWindows(node(), installed=[OLD]), E.READY, ""),
    (FakeWindows(node("libusb0", "oem6.inf", 0), installed=[OLD, NEW]), E.READY, ""),
    (FakeWindows(node("libusb0", "oem12.inf", 0), installed=[OLD, NEW]), E.ALREADY, ""),
    (FakeWindows(node("libusb0", "oem12.inf", 10), installed=[NEW]), E.NOT_RUNNING, ""),
    (FakeWindows(node("libusb0", "oem7.inf", 0), installed=[OURS_OLD]), E.OTHER_LIBUSB0,
     "libusb-win32"),
    (FakeWindows(node("libusb0", "oem7.inf", 52), installed=[OURS_OLD]), E.OTHER_PACKAGE,
     "libusb-win32"),
    (FakeWindows(node("WinUSB", "oem9.inf", 0)), E.OTHER_DRIVER, "WinUSB"),
    (FakeWindows(node("i1", "oem9.inf", 0), installed=[ARGYLL]), E.OTHER_DRIVER, "i1"),
    (FakeWindows(node(), installed=[ARGYLL]), E.OTHER_PACKAGE, "ArgyllCMS"),
    (FakeWindows(node(), installed=[OURS_OLD, ARGYLL]), E.OTHER_PACKAGE, "ArgyllCMS"),
    (FakeWindows(node(), installed=[NEW._replace(hash="d" * 64, version="1.6.0.0")]),
     E.NEWER_THERE, ""),
    (FakeWindows(), E.NOT_CONNECTED, ""),
    (FakeWindows(node(present=False)), E.NOT_CONNECTED, ""),
    (FakeWindows(node(), node(tail="2")), E.SEVERAL, ""),
    (FakeWindows(node(), fits=False), E.NOT_THIS_WINDOWS, ""),
])
def test_what_is_found(win, want, other):
    seen = sd.look(*STUDIO, win)
    assert (seen.ending, seen.other) == (want, other)
    assert win.calls == []


def test_a_left_over_driver_file_counts_only_while_a_device_is_on_it():
    path = r"C:\x\libusb0.sys"
    absent = node("libusb0", "oem7.inf", 0, present=False, ids=("0971", "2007"))
    for digest in ("e" * 64, ""):                       # another file, or one we cannot read
        seen = sd.look(*STUDIO, FakeWindows(node(), absent, file=(path, digest)))
        assert (seen.ending, seen.other) == (E.OTHER_PACKAGE, path)
    assert sd.look(*STUDIO, FakeWindows(node(), file=(path, "e" * 64))).ending is E.READY
    # remembered, and nothing to lose: the file is gone, or it is the signed one already (the
    # virtual machine of 31 Dec 2026 remembered a device whose package had been removed)
    # also when that is the older signed one: this is why its line stays in the table
    for file in (("", ""), *((path, p.files["arm64/libusb0.sys"]) for p in sd.APPROVED_PACKAGES)):
        win = FakeWindows(node(), absent, file=file)
        assert sd.look(*STUDIO, win).ending is E.READY and go(win) == (E.DONE, 0)


@pytest.mark.parametrize("user", [User("USB\\VID_1234&PID_5678&MI_00\\1", "oem7.inf"),
                                  User("{36fc9e60-c465-11cf-8056-444553540000}", "a filter")])
def test_an_interface_or_a_filter_on_the_other_file_counts(user):
    path = r"C:\x\libusb0.sys"
    win = FakeWindows(node(), users=[user], file=(path, "e" * 64))
    seen = sd.look(*STUDIO, win)
    assert (seen.ending, seen.other) == (E.OTHER_PACKAGE, path)
    assert go(win) == (E.OTHER_PACKAGE, 0) and win.calls == []


def test_an_installation_says_when_it_moves_another_instrument():
    other = node("libusb0", "oem5.inf", 0, ids=("0971", "2000"))
    assert sd.look(*STUDIO, FakeWindows(node(), other, installed=[OLDER])).moves
    assert not sd.look(*STUDIO, FakeWindows(node("libusb0", "oem5.inf", 0),
                                            installed=[OLDER])).moves
    other = other._replace(inf="oem12.inf")
    assert not sd.look(*STUDIO, FakeWindows(node(), other, installed=[NEW, OLDER])).moves


NEWER = NEW._replace(inf="oem20.inf", hash="d" * 64, version="1.6.0.0")


@pytest.mark.parametrize("has", [NEW, OLD, OLDER, NEWER])
@pytest.mark.parametrize("there, stop", [
    ([], None), ([OLD, NEW], None), ([ARGYLL], E.OTHER_PACKAGE), ([OURS_OLD], E.OTHER_PACKAGE),
    ([NEWER], E.NEWER_THERE)])
def test_a_driver_that_could_not_come_back_is_not_taken_away(has, there, stop):
    """Whatever would stop the next installation stops the removal too."""
    if has is NEWER:
        stop = stop or E.NEWER_THERE
    win = FakeWindows(node("libusb0", has.inf, 0), installed=dict.fromkeys([has, *there]))
    seen = sd.look(*STUDIO, win)
    assert seen.stop is stop and seen.removable == (stop is None)
    ending = sd.remove(*STUDIO, win)
    if stop is None:
        assert ending == (E.DONE, 0) and go(win) == (E.DONE, 0)       # there and back again
    else:
        assert ending == (stop, 0) and win.calls == [] and win.nodes[0].inf == has.inf


@pytest.mark.parametrize("ids", [("1a86", "7523"), ("0765", "5001"), ("04d8", "fe17"),
                                 ("273f", "1001"), ("085c", "0c00"), ("dead", "beef")])
def test_no_serial_no_hid_and_no_unknown_device(ids):
    win = FakeWindows(node(ids=ids))
    assert sd.look(*ids, win).ending is E.NOT_ALLOWED
    assert sd.assign(*ids, win, sd.package_dir())[0] is E.NOT_ALLOWED and win.calls == []


# ---- assigning --------------------------------------------------------------------------

def test_from_no_driver():
    win = FakeWindows(node())
    assert go(win) == (E.DONE, 0)
    assert win.calls == ["add", "assign oem12.inf"]
    assert win.nodes[0].service == "libusb0"


def test_a_package_that_is_there_is_not_added_again():
    win = FakeWindows(node(), installed=[NEW])
    assert go(win) == (E.DONE, 0) and win.calls == ["assign oem12.inf"]


def test_the_package_of_before_is_replaced_only_on_request_and_nothing_else_is_touched():
    """1.5.0.0 on two instruments. Looking changes nothing; an installation moves the one that was
    asked for, says that the other one's driver file changes too, and leaves both packages there."""
    other = node("libusb0", "oem6.inf", 0, ids=("0971", "2000"))
    win = FakeWindows(node("libusb0", "oem6.inf", 0), other, installed=[OLD])
    seen = sd.look(*STUDIO, win)
    assert (seen.ending, seen.has, seen.moves, seen.removable) == (E.READY, OLD, True, True)
    assert win.calls == [] and win.nodes[0].inf == OLD.inf
    assert go(win) == (E.DONE, 0) and win.calls == ["add", "assign oem12.inf"]
    assert win.installed == [OLD, NEW] and win.nodes[1] == other
    # both are there now: the second instrument follows without adding the package again
    assert sd.assign("0971", "2000", win, sd.package_dir()) == (E.DONE, 0)
    assert win.calls[2:] == ["assign oem12.inf"]


def test_a_failed_update_goes_back_to_the_package_windows_has_kept():
    """Without any file of the old package: this build does not carry them."""
    win = FakeWindows(node("libusb0", "oem6.inf", 0), installed=[OLD], fail={"late"})
    assert go(win)[0] is E.FAILED_RESTORED
    assert win.calls == ["add", "assign oem12.inf", "assign oem6.inf"]
    assert win.nodes[0].inf == OLD.inf and not sd.package_dir(BEFORE).exists()


@pytest.mark.parametrize("has", [OLD, NEW])
def test_remove_takes_the_instruments_own_driver_away_and_no_package(has):
    other = node("libusb0", "oem6.inf", 0, ids=("0971", "2000"))
    win = FakeWindows(node("libusb0", has.inf, 0), other, installed=[OLD, NEW])
    assert sd.remove(*STUDIO, win) == (E.DONE, 0) and win.calls == ["no driver"]
    assert win.nodes[0].inf == "" and win.nodes[1] == other and win.installed == [OLD, NEW]


def test_a_program_of_before_does_not_go_back_from_the_new_package():
    """What 4.3.144 to 4.3.148 do on a computer that has 1.5.0.1 already: nothing."""
    for nodes in ([node()], [node("libusb0", NEW.inf, 0)]):
        win = FakeWindows(*nodes, installed=[NEW])
        seen = sd.look(*STUDIO, win, BEFORE)
        assert seen.ending is E.NEWER_THERE or seen.stop is E.NEWER_THERE
        assert not seen.removable
        assert sd.assign(*STUDIO, win, sd.package_dir(), BEFORE) == (E.NEWER_THERE, 0)
        assert win.calls == []


def test_an_older_signed_package_is_replaced():
    win = FakeWindows(node("libusb0", "oem5.inf", 0), installed=[OLDER])
    assert go(win) == (E.DONE, 0) and win.nodes[0].inf == "oem12.inf"


@pytest.mark.parametrize("fail, want, calls", [
    ({"signature"}, (E.BAD_PACKAGE, 0), ["add"]),
    ({"add"}, (E.NOT_ACCEPTED, 0xE0000243), ["add"]),
    ({"early"}, (E.FAILED_UNCHANGED, 5), ["add", "assign oem12.inf"]),
    ({"late"}, (E.FAILED_RESTORED, 0xE0000247), ["add", "assign oem12.inf", "no driver"]),
    ({"dead"}, (E.FAILED_RESTORED, 0), ["add", "assign oem12.inf", "no driver"]),
    ({"late", "back"}, (E.FAILED_NOT_RESTORED, 0xE0000247),
     ["add", "assign oem12.inf", "no driver"]),
    ({"restart"}, (E.RESTART, 0), ["add", "assign oem12.inf"]),
])
def test_what_goes_wrong_leaves_nothing_half_done(fail, want, calls):
    win = FakeWindows(node(), fail=fail)
    assert go(win) == want and win.calls == calls
    if want[0] in (E.BAD_PACKAGE, E.NOT_ACCEPTED, E.FAILED_UNCHANGED, E.FAILED_RESTORED):
        assert win.nodes == [node()]


def test_a_failed_change_goes_back_to_the_older_signed_package():
    win = FakeWindows(node("libusb0", "oem5.inf", 0), installed=[OLDER], fail={"late"})
    assert go(win)[0] is E.FAILED_RESTORED
    assert win.calls[-1] == "assign oem5.inf" and win.nodes[0].inf == "oem5.inf"


def test_a_damaged_package_changes_nothing(tmp_path):
    win = FakeWindows(node())
    assert sd.assign(*STUDIO, win, tmp_path) == (E.BAD_PACKAGE, 0) and win.calls == []


def test_without_administrator_nothing_happens():
    win = FakeWindows(node(), admin=False)
    assert go(win) == (E.NOT_ADMIN, 0) and win.calls == []


# ---- the exit code, and the elevated start -----------------------------------------------

def test_the_exit_code_carries_ending_and_windows_error():
    seen = set()
    for ending in E:
        for error in (0, 5, 0x534, 0xE0000243):
            code = sd.pack(ending, error)
            assert 0 <= code < 2 ** 31
            if ending is not E.DONE:
                assert sd.unpack(code) == (ending, error)
                seen.add(code)
    assert len(seen) == 4 * (len(E) - 1)
    assert sd.unpack(0) == (E.DONE, 0) and sd.unpack(None) == (None, 0)
    for foreign in (1, 2, 259, 0xC0000005, 0xFFFFFFFF):
        assert sd.unpack(foreign)[0] is None


@pytest.mark.parametrize("argv", [["x"], ["x", "--other"], ["x", sd.ARGUMENT],
                                  ["x", sd.ARGUMENT, "0765:6008", "more"]])
def test_an_ordinary_start_is_left_alone(monkeypatch, argv):
    monkeypatch.setattr(sd.os, "_exit", lambda c: pytest.fail("ended"))
    sd.run_if_asked(argv)


@pytest.mark.parametrize("ids", ["0765:6008 & calc", "*", "", "765:6008"])
def test_a_strange_id_ends_the_elevated_step(monkeypatch, ids):
    class Ended(BaseException):
        pass

    def end(code):
        raise Ended(code)
    monkeypatch.setattr(sd.os, "_exit", end)
    with pytest.raises(Ended) as got:
        sd.run_if_asked(["x", sd.ARGUMENT, ids])
    assert sd.unpack(got.value.args[0])[0] is E.NOT_ALLOWED


def test_main_asks_before_logging_and_before_qt():
    src = (ROOT / "main.py").read_text(encoding="utf-8")
    at = src.index(f'"{sd.ARGUMENT}" in sys.argv[1:2]')
    assert at < src.index("\nconfigure_logging()") and at < src.index("from PyQt6")
    assert "sys.exit(2)" in src[at:at + 400]      # never the app as administrator


def test_the_module_needs_nothing_but_python():
    tree = ast.parse((ROOT / "core/usb_signed_driver.py").read_text(encoding="utf-8"))
    for n in ast.walk(tree):
        names = [a.name for a in n.names] if isinstance(n, ast.Import) else \
            [n.module] if isinstance(n, ast.ImportFrom) else []
        for name in names:
            top = name.split(".")[0]
            assert top in sys.stdlib_module_names or top in ("core", "winreg"), name


def test_nothing_a_virus_scanner_dislikes():
    text = (ROOT / "core/usb_signed_driver.py").read_text(encoding="utf-8")
    code = re.sub(r'""".*?"""', "", text, flags=re.S)
    code = "\n".join(line.split("#")[0] for line in code.splitlines()).lower()
    for word in ("subprocess", "popen", "encodedcommand", "urlopen", "http", "createprocess",
                 "powershell"):
        assert word not in code, word


# ---- which way, and x64 as before ---------------------------------------------------------

def _windows(monkeypatch, *, arm=True, build=26100, test_mode=False, win=None):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "getwindowsversion", lambda: SimpleNamespace(build=build),
                        raising=False)
    monkeypatch.setattr(ul, "machine_is_arm64", lambda: arm)
    monkeypatch.setattr(inst, "windows_test_mode", lambda: test_mode)
    if win is not None:
        monkeypatch.setattr(sd, "Windows", lambda: win)


@pytest.mark.parametrize("arm, build, want", [(True, 26100, True), (True, 19045, False),
                                              (False, 26100, False)])
def test_only_windows_11_on_arm(monkeypatch, arm, build, want):
    _windows(monkeypatch, arm=arm, build=build)
    assert inst.signed_way_possible() is want


def test_a_build_without_the_package_goes_the_old_way(monkeypatch, tmp_path):
    _windows(monkeypatch)
    monkeypatch.setattr(sd, "package_dir", lambda *a: tmp_path)
    assert not inst.signed_way_possible()
    assert inst.arm_way(DEVICE) == (ArmWay.OLD, None)


@pytest.mark.parametrize("win, test_mode, way", [
    (FakeWindows(node()), False, ArmWay.SIGNED),
    (FakeWindows(node()), True, ArmWay.SIGNED),
    (FakeWindows(node("libusb0", "oem12.inf", 0), installed=[NEW]), True, ArmWay.DONE),
    (FakeWindows(node(), installed=[OURS_OLD]), False, ArmWay.BLOCKED),
    (FakeWindows(node(), installed=[OURS_OLD]), None, ArmWay.BLOCKED),
    (FakeWindows(node(), installed=[OURS_OLD]), True, ArmWay.OLD),
    (FakeWindows(node(), installed=[OURS_OLD, NEW]), True, ArmWay.BLOCKED),
    (FakeWindows(node("libusb0", "oem12.inf", 10), installed=[NEW]), True, ArmWay.BLOCKED),
    (FakeWindows(node(), node(tail="2")), True, ArmWay.BLOCKED),
])
def test_the_way(monkeypatch, win, test_mode, way):
    _windows(monkeypatch, test_mode=test_mode, win=win)
    assert inst.arm_way(DEVICE)[0] is way


def test_a_computer_that_cannot_be_read_is_left_alone(monkeypatch):
    class Broken(FakeWindows):
        def usb_nodes(self):
            raise OSError("no")
    _windows(monkeypatch, win=Broken())
    way, seen = inst.arm_way(DEVICE)
    assert way is ArmWay.BLOCKED and seen.ending is E.UNEXPECTED


def _runs(monkeypatch, tmp_path, *answers):
    """Every program started as administrator; *answers* is what each one answers."""
    started, left = [], list(answers)

    def run(program, args, **kw):
        started.append((Path(program).name, args, kw["label"], kw.get("show", 0)))
        return left.pop(0)
    monkeypatch.setattr(inst, "_run_elevated", run)
    wdi = tmp_path / "wdi_simple.exe"
    wdi.write_bytes(b"x")
    monkeypatch.setattr(inst, "_wdi_simple_path", lambda: wdi)
    return started


def test_x64_starts_exactly_what_it_always_started(monkeypatch, tmp_path):
    _windows(monkeypatch, arm=False)
    monkeypatch.setattr(sd, "Windows", lambda: pytest.fail("the signed way on x64"))
    monkeypatch.setattr(sd, "look", lambda *a, **k: pytest.fail("the signed way on x64"))
    started = _runs(monkeypatch, tmp_path, (A.INSTALLED, 0))
    assert inst.install_winusb(DEVICE) is A.INSTALLED
    assert started == [("wdi_simple.exe", inst.wdi_simple_args(DEVICE), "wdi-simple", 0)]


@pytest.mark.parametrize("ending, want", [
    (E.DONE, A.INSTALLED), (E.ALREADY, A.INSTALLED), (E.RESTART, A.RESTART_NEEDED),
    (E.NOT_ACCEPTED, A.SIGNED_FAILED), (E.BAD_PACKAGE, A.SIGNED_FAILED),
    (E.FAILED_UNCHANGED, A.SIGNED_FAILED), (E.FAILED_RESTORED, A.SIGNED_FAILED),
    (E.UNEXPECTED, A.SIGNED_NOT_RESTORED), (E.FAILED_NOT_RESTORED, A.SIGNED_NOT_RESTORED),
    (E.OTHER_PACKAGE, A.STOPPED_BEFORE), (E.NOT_CONNECTED, A.STOPPED_BEFORE),
    (E.NOT_ADMIN, A.STOPPED_BEFORE)])
def test_what_the_elevated_step_answers(monkeypatch, tmp_path, ending, want):
    _windows(monkeypatch, win=FakeWindows(node()))
    code = sd.pack(ending)
    started = _runs(monkeypatch, tmp_path, (A.FAILED if code else A.INSTALLED, code))
    assert inst.install_winusb(DEVICE) is want
    (program, args, _label, show), = started
    assert args.endswith(f"{sd.ARGUMENT} 0765:6008") and show == 1
    assert "wdi" not in program


def test_a_crash_or_a_no_is_what_it_is(monkeypatch, tmp_path):
    _windows(monkeypatch, win=FakeWindows(node()))
    _runs(monkeypatch, tmp_path, (A.FAILED, 0xC0000005), (A.CANCELLED_AT_PROMPT, None),
          (A.STILL_RUNNING, None))
    assert [inst.install_winusb(DEVICE) for _ in range(3)] == [
        A.SIGNED_NOT_RESTORED, A.CANCELLED_AT_PROMPT, A.STILL_RUNNING]


@pytest.mark.parametrize("test_mode, installed, second", [
    (True, [], True), (False, [], False), (None, [], False), (True, [OLDER], False),
    (True, [OLD], False)])
def test_the_old_way_follows_only_with_test_mode_on(monkeypatch, tmp_path, test_mode, installed,
                                                    second):
    _windows(monkeypatch, test_mode=test_mode, win=FakeWindows(node(), installed=installed))
    started = _runs(monkeypatch, tmp_path, (A.FAILED, sd.pack(E.NOT_ACCEPTED, 0xE0000243)),
                    (A.INSTALLED, 0))
    got = inst.install_winusb(DEVICE)
    assert [s[2] for s in started] == ["signed USB driver"] + ["wdi-simple"] * second
    assert got is (A.INSTALLED if second else A.SIGNED_FAILED)


def test_a_blocked_instrument_starts_nothing(monkeypatch, tmp_path):
    _windows(monkeypatch, win=FakeWindows(node(), installed=[OURS_OLD]))
    started = _runs(monkeypatch, tmp_path)
    assert inst.install_winusb(DEVICE) is A.STOPPED_BEFORE and started == []


def test_a_serial_adapter_is_refused_before_any_way(monkeypatch, tmp_path):
    _windows(monkeypatch, win=FakeWindows(node(ids=("1a86", "7523"))))
    started = _runs(monkeypatch, tmp_path)
    assert inst.install_winusb(inst.UsbDevice("1a86", "7523", "x", False)) is A.REFUSED
    assert started == []


# ---- the list of instruments ----------------------------------------------------------------

def test_what_needs_no_driver_is_not_offered_one():
    assert not set(inst.HID_COLORIMETERS) & set(inst.KNOWN_COLORIMETERS)
    assert ("04d8", "fe17") not in {**inst.HID_COLORIMETERS, **inst.KNOWN_COLORIMETERS}
    entries = [(f"VID_{v.upper()}&PID_{p.upper()}", [("1", "")])
               for v, p in [*inst.HID_COLORIMETERS, ("04d8", "fe17")]]
    assert inst.attached_devices(entries, None) == []


def test_every_offered_id_is_in_argylls_source():
    """04D8:FE17 is in ArgyllCMS.inf and in no source file of ArgyllCMS 3.5.0."""
    src = (ROOT / "native/instlib/insttypes.c").read_text(encoding="latin-1").lower()
    vendor, pairs = "", set()
    for kind, number in re.findall(r"id(vendor|product) == 0x([0-9a-f]{4})", src):
        if kind == "vendor":
            vendor = number
        else:
            pairs.add((vendor, number))
    assert ("0971", "2000") in pairs and ("0765", "2000") not in pairs
    assert set(inst.KNOWN_COLORIMETERS) <= pairs
    assert "fe17" not in src


def test_the_structures_have_the_sizes_of_64_bit_windows():
    """Windows checks `cbSize`. A character has 2 bytes there and 4 on a Mac or on Linux."""
    import ctypes
    wide = ctypes.sizeof(ctypes.c_wchar) - 2
    for struct, characters, size in ((sd._Guid, 0, 16), (sd._DevInfo, 0, 32),
                                     (sd._Params, 260, 584), (sd._Drv, 3 * 256, 1568),
                                     (sd._Signer, 3 * 260, 1564)):
        assert ctypes.sizeof(struct) - characters * wide == size, struct.__name__


def test_the_elevated_half_opens_no_log_file():
    """It runs with administrator rights: a file in the user's folder is not its to open. The modules
    it asks fetch a logger at import, and the first logger opens ChromIQ's log."""
    import subprocess
    import sys
    code = ("import logging, core.usb_signed_driver as sd; sd.no_log_file(); "
            "import core.usb_driver_installer, core.usb_library, core.usb_driver_report, "
            "core.ch34x_driver; print([type(h).__name__ for h in logging.getLogger().handlers])")
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True,
                         encoding="utf-8", timeout=300)
    assert out.stdout.strip() == "['NullHandler']", out.stdout + out.stderr
    source = inspect.getsource(sd.run_if_asked)
    assert source.index("no_log_file()") < source.index("assign(")
