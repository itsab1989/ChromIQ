"""scripts/gate_tier.py asks for the camera accuracy check (in no gate,
``pytest --runcamera-accuracy -m camera_accuracy``) when the camera printer
Beta's code or its simulated tests changed (2026-12-13)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _gate_tier():
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        import gate_tier
    finally:
        sys.path.pop(0)
    return gate_tier


@pytest.mark.parametrize("path,asks", [
    ("workflow/camera_printer/values.py", True),
    ("ui/dialogs/scanin_camera_printer.py", True),
    ("tests/camera_printer/sim/case.py", True),
    ("tests/test_camera_printer_sim_e2e.py", True),
    ("tests/test_camera_printer_fast_accuracy.py", True),
    ("ui/dialogs/scanin_dialog.py", False),
    ("tests/test_camera_printer_window.py", False),
    ("workflow/camera_frame/support.py", False),
    ("CLAUDE.md", False),
])
def test_the_camera_paths_ask_for_the_check(path, asks):
    assert bool(_gate_tier().reasons_for_camera_accuracy([path])) is asks


def test_every_listed_path_exists():
    for p in _gate_tier().CAMERA_ACCURACY_PATHS:
        if p.endswith("_"):
            assert list(ROOT.glob(p + "*")), p
        else:
            assert (ROOT / p).exists(), p


def test_the_advice_names_the_command(capsys, monkeypatch):
    gt = _gate_tier()
    monkeypatch.setattr(gt, "changed_files",
                        lambda base: ["workflow/camera_printer/checks.py"])
    assert gt.main(["--base", "HEAD"]) == 0
    out = capsys.readouterr().out
    assert "run the camera accuracy check: pytest --runcamera-accuracy " \
           "-m camera_accuracy" in out
    assert "workflow/camera_printer/checks.py" in out


def test_quiet_stays_one_word(capsys, monkeypatch):
    gt = _gate_tier()
    monkeypatch.setattr(gt, "changed_files",
                        lambda base: ["workflow/camera_printer/checks.py"])
    gt.main(["--base", "HEAD", "--quiet"])
    assert capsys.readouterr().out.strip() in ("FULL", "NORMAL")


def test_the_marker_is_registered_and_skipped_without_the_option():
    ini = (ROOT / "pytest.ini").read_text(encoding="utf-8")
    assert "camera_accuracy:" in ini
    conf = (ROOT / "tests" / "conftest.py").read_text(encoding="utf-8")
    assert '"--runcamera-accuracy"' in conf
    for f in ROOT.glob("tests/test_camera_printer_sim_*.py"):
        text = f.read_text(encoding="utf-8")
        assert "pytest.mark.camera_accuracy" in text, f.name
        assert "pytest.mark.slow" not in text, f.name
