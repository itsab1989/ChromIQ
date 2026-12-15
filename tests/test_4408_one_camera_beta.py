"""ONE camera Beta (4.3.108, Basti 2026-12-14): "those options are the reason
i would have preferred all of this to be in one beta ... the dcp option should
merge into this as well because all of this touches the same tool".

The three switches "Frame for camera photos", "DCP camera profiles in the
scanner and camera tool" and "Printer profile measured with a camera" are one,
"Camera profiles (beta)" (`workflow.camera_beta`). Pinned here:

* the migration: on when any of the three old keys was on, nothing written
  otherwise, the old keys left where they are, a new key already stored kept;
* every reader asks the one switch (the old keys are read by nothing else);
* Preferences > Beta has one row, with the lens database under it, the Raw
  photos paths following it, and it writes only its own key, only on change;
* the scanner and camera window: on shows all three parts, off none of them.
"""
from __future__ import annotations

import inspect
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSettings                        # noqa: E402

from core.settings import AppSettings                     # noqa: E402
from workflow import camera_beta                          # noqa: E402

OLD = ("camera_frame_beta", "dcp_profiles_beta", "camera_printer_beta")


def _store(tmp_path, text: "str | None" = None, **values) -> AppSettings:
    ini = tmp_path / "t.ini"
    if text is not None:
        ini.write_text(text, encoding="utf-8")
    s = AppSettings()
    s._qs = QSettings(str(ini), QSettings.Format.IniFormat)
    for k, v in values.items():
        s._qs.setValue(k, v)
    return s


@pytest.fixture
def latched():
    before = camera_beta.fixed_value()
    yield camera_beta.set_enabled_for_this_process
    camera_beta.set_enabled_for_this_process(before)


# ------------------------------------------------------------ the migration
@pytest.mark.parametrize("old", OLD)
def test_each_old_switch_alone_turns_the_one_switch_on(tmp_path, old):
    s = _store(tmp_path, **{old: True, "settings_schema": 37})
    s.migrate()
    assert s.get("camera_profiles_beta") is True
    assert camera_beta.stored_value(s) is True
    # the old key is read once and left alone
    assert s.is_stored(old)


@pytest.mark.parametrize("old", OLD)
def test_an_old_switch_written_by_qt_as_text_counts_too(tmp_path, old):
    s = _store(tmp_path, f"[General]\n{old}=true\nsettings_schema=37\n")
    s.migrate()
    assert camera_beta.stored_value(s) is True


def test_none_on_leaves_it_off_and_writes_nothing(tmp_path):
    s = _store(tmp_path, **{"camera_frame_beta": False,
                            "dcp_profiles_beta": False,
                            "settings_schema": 37})
    s.migrate()
    assert not s.is_stored("camera_profiles_beta")
    assert camera_beta.stored_value(s) is False
    (tmp_path / "empty").mkdir()
    empty = _store(tmp_path / "empty", settings_schema=37)
    empty.migrate()
    assert not empty.is_stored("camera_profiles_beta")


def test_a_new_key_already_stored_is_kept(tmp_path):
    s = _store(tmp_path, **{"camera_frame_beta": True,
                            "camera_profiles_beta": False,
                            "settings_schema": 37})
    s.migrate()
    assert camera_beta.stored_value(s) is False


def test_the_migration_runs_once(tmp_path):
    from core.settings import SETTINGS_SCHEMA
    assert SETTINGS_SCHEMA >= 38
    s = _store(tmp_path, **{"dcp_profiles_beta": True,
                            "settings_schema": SETTINGS_SCHEMA})
    s.migrate()
    assert not s.is_stored("camera_profiles_beta")


# ---------------------------------------------------------- one switch only
def test_every_reader_asks_the_one_switch(tmp_path, latched):
    from workflow import dcp_profile
    from workflow.camera_frame import support as frame
    from workflow.camera_printer import support as printer
    assert frame.camera_frame_enabled is camera_beta.enabled
    assert printer.camera_printer_enabled is camera_beta.enabled
    assert frame.SETTING == printer.SETTING == camera_beta.SETTING \
        == "camera_profiles_beta"
    latched(True)
    assert frame.camera_frame_enabled() and printer.camera_printer_enabled()
    latched(False)
    assert not (frame.camera_frame_enabled()
                or printer.camera_printer_enabled())
    # before a value is fixed (no main(): tests, bare drivers) the DCP part
    # looks at the store it is given, and only at the one key
    latched(None)
    assert dcp_profile.dcp_beta_on(_store(tmp_path, camera_profiles_beta=True))
    for old in OLD:
        d = tmp_path / old
        d.mkdir()
        assert not dcp_profile.dcp_beta_on(_store(d, **{old: True}))


def test_the_dcp_part_follows_the_restart_like_the_rest(tmp_path, latched):
    """Review of 4.3.108: ticked or unticked without a restart, the DCP part
    must not change while the frame and printer parts wait for the restart.
    Once main() has fixed the session's value, that value answers."""
    from workflow import dcp_profile
    on_store = _store(tmp_path, camera_profiles_beta=True)
    (tmp_path / "off").mkdir()
    off_store = _store(tmp_path / "off")
    camera_beta.latch_from(off_store)          # the session started off
    assert not dcp_profile.dcp_beta_on(on_store)   # ticked, not restarted
    camera_beta.latch_from(on_store)           # the session started on
    assert dcp_profile.dcp_beta_on(off_store)      # unticked, not restarted
    # a value only read lazily (no latch) does not count as fixed
    latched(None)
    camera_beta.enabled()                       # reads the (sandboxed) store
    assert camera_beta.fixed_value() is None
    assert dcp_profile.dcp_beta_on(on_store)


def test_no_code_reads_an_old_key():
    """Only the migration and the module that names them for it."""
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[1]
    allowed = {"core/settings.py", "workflow/camera_beta.py",
               "ui/dialogs/camera_beta_help.py"}
    hits = []
    for top in ("core", "ui", "workflow", "main.py"):
        paths = [root / top] if top.endswith(".py") else \
            (root / top).rglob("*.py")
        for p in paths:
            rel = p.relative_to(root).as_posix()
            if rel in allowed:
                continue
            text = p.read_text(encoding="utf-8")
            for old in OLD:
                if f'"{old}"' in text or f"'{old}'" in text:
                    hits.append((rel, old))
    assert not hits, hits


def test_the_registry_and_the_header_name_the_one_switch():
    from core import beta_registry, session_header
    assert "camera_profiles_beta" in beta_registry.BETA_SWITCHES
    for old in OLD:
        assert old not in beta_registry.BETA_SWITCHES
    src = inspect.getsource(session_header._latched)
    assert '"workflow.camera_beta"' in src
    assert "camera_frame.support" not in src
    assert "camera_printer.support" not in src


# --------------------------------------------------------------- Preferences
def _prefs(tmp_path, **values):
    from ui.dialogs import settings_dialog as sd
    s = _store(tmp_path, **values)
    return s, sd.SettingsDialog(s, None)


def test_preferences_has_one_row_and_the_lens_database_under_it(
        qapp, tmp_path, latched, monkeypatch):
    from PyQt6.QtWidgets import QCheckBox, QMessageBox
    from core.i18n import tr
    latched(False)
    monkeypatch.setattr(QMessageBox, "exec",
                        lambda b: QMessageBox.StandardButton.Ok)
    s, dlg = _prefs(tmp_path)
    try:
        texts = [b.text() for b in dlg.findChildren(QCheckBox)]
        assert texts.count(tr("Camera profiles (beta)")) == 1
        for gone in ("Frame for camera photos (beta)",
                     "DCP camera profiles in the scanner and camera tool (beta)",
                     "Printer profile measured with a camera (beta)"):
            assert tr(gone) not in texts
        for gone in ("_dcp_beta_check", "_camera_frame_check",
                     "_camera_printer_check"):
            assert not hasattr(dlg, gone)
        box = dlg._camera_beta_check
        assert not box.isChecked()
        assert dlg._lens_db_box.isHidden()
        assert dlg._raw_paths_group.isHidden()
        box.click()                                   # asks, "Turn it on"
        assert box.isChecked()
        assert not dlg._lens_db_box.isHidden()
        assert not dlg._raw_paths_group.isHidden()
        assert not dlg._camera_beta_restart_hint.isHidden()
        dlg._save_and_close()
        assert s.get("camera_profiles_beta") is True
        for old in OLD:
            assert not s.is_stored(old)
    finally:
        dlg.deleteLater()


def test_preferences_closed_with_ok_writes_nothing_for_a_switch_never_ticked(
        qapp, tmp_path, latched):
    latched(False)
    s, dlg = _prefs(tmp_path)
    try:
        dlg._save_and_close()
        assert not s.is_stored("camera_profiles_beta")
        for old in OLD:
            assert not s.is_stored(old)
    finally:
        dlg.deleteLater()


def test_preferences_shows_a_migrated_switch_ticked(qapp, tmp_path, latched):
    latched(True)
    s = _store(tmp_path, **{"camera_printer_beta": True,
                            "settings_schema": 37})
    s.migrate()
    from ui.dialogs import settings_dialog as sd
    dlg = sd.SettingsDialog(s, None)
    try:
        assert dlg._camera_beta_check.isChecked()
        assert dlg._camera_beta_restart_hint.isHidden()
    finally:
        dlg.deleteLater()


def test_the_help_explains_all_three_parts_and_the_question_asks():
    from ui.dialogs import camera_beta_help as H
    text = H.beta_help()
    for part in ("Part 1", "Part 2", "Part 3", "frame", "DCP",
                 "Usage scenario", "Lensfun", "restart", "**Default:** off"):
        assert part in text, part
    assert "—" not in text and "—" not in H.consent_text()
    assert "Would you like to switch it on?" in H.consent_text()


# --------------------------------------------- the scanner and camera window
class _Runner:
    is_running = False

    def run(self, *a, **k):
        raise AssertionError("no Argyll in this test")


def _scanner(tmp_path, on: bool):
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    s = _store(tmp_path, camera_profiles_beta=on) if on else _store(tmp_path)
    return ScannerProfileDialog(_Runner(), s)


def _scenarios(dlg) -> int:
    return dlg._scenario_combo.count()


def test_on_shows_all_three_parts(qapp, tmp_path, latched):
    latched(True)
    dlg = _scanner(tmp_path, True)
    try:
        assert dlg._dcp_box is not None                        # DCP part
        assert dlg._fall_off_box is not None                   # frame part
        assert dlg._lens_box is not None
        assert _scenarios(dlg) == 6     # printer part (+ camera everyday, 4.3.112)
    finally:
        dlg.deleteLater()


def test_off_shows_none_of_them(qapp, tmp_path, latched):
    latched(False)
    dlg = _scanner(tmp_path, False)
    try:
        assert dlg._dcp_box is None
        assert dlg._fall_off_box is None
        assert dlg._lens_box is None
        assert _scenarios(dlg) == 3
        assert getattr(dlg, "_install_dcp_btn", None) is None
    finally:
        dlg.deleteLater()


def test_old_keys_alone_turn_on_nothing_without_the_migration(
        qapp, tmp_path, latched):
    """A store the migration has not seen yet is not read by the window:
    only `camera_profiles_beta` counts (main() migrates before the window)."""
    latched(False)
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    s = _store(tmp_path, **{k: True for k in OLD})
    dlg = ScannerProfileDialog(_Runner(), s)
    try:
        assert dlg._dcp_box is None and _scenarios(dlg) == 3
    finally:
        dlg.deleteLater()


def test_main_latches_the_one_switch_after_the_migration():
    import main
    src = inspect.getsource(main)
    assert src.index("settings.migrate()") < src.index(
        "_latch_camera(settings)")
    assert "camera_frame.support import latch_from" not in src
    assert "camera_printer.support import latch_from" not in src
