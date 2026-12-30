"""The i1Pro 2 dual scan left Beta in a version that was not certain while it was built, so no
text, comment or specification names one. ``workflow/dual_scan/session.py::OUT_OF_BETA_SINCE`` is the
one place for it, and this test is what remembers it: it turns red with the first version bump that
leaves it empty, and when the version named there says nothing of it in CHANGELOG.md."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
#: the last released version whose dual scan is a Beta option
LAST_WITH_BETA = (4, 3, 136)


def _numbers(version: str) -> tuple:
    m = re.match(r"v?(\d+)\.(\d+)\.(\d+)", version)
    assert m, version
    return tuple(int(x) for x in m.groups())


def problem(since: str, app: str, changelog: str) -> str:
    """What is wrong with OUT_OF_BETA_SINCE for this app version, or ""."""
    if not since:
        return "" if _numbers(app) <= LAST_WITH_BETA else (
            f"ChromIQ is now {app}: fill in OUT_OF_BETA_SINCE in workflow/dual_scan/session.py with "
            "the version that ships the dual scan outside Beta")
    if _numbers(since) <= LAST_WITH_BETA:
        return f"{since} was released with the dual scan as a Beta option"
    if _numbers(app) < _numbers(since):
        return ""                      # named before its own bump
    part = re.search(rf"^## v?{re.escape(since)}\b.*?(?=^## |\Z)", changelog, re.S | re.M)
    if part is None or "dual scan" not in part.group(0).lower():
        return f"CHANGELOG.md says nothing of the dual scan under {since}"
    return ""


def test_the_first_version_is_not_forgotten():
    from core.version import APP_VERSION
    from workflow.dual_scan.session import OUT_OF_BETA_SINCE
    said = problem(OUT_OF_BETA_SINCE, APP_VERSION,
                   (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
    assert not said, said


@pytest.mark.parametrize("since,app,log,ok", [
    ("", "4.3.136", "", True),
    ("", "4.3.137", "", False),                                       # the bump forgot it
    ("", "4.4.0-beta.1", "", False),
    ("4.3.137", "4.3.136", "", True),
    ("4.3.137", "4.3.137", "## v4.3.137\n* The dual scan is no Beta.\n## v4.3.136\n", True),
    ("4.3.137", "4.3.137", "## v4.3.137\n* x\n## v4.3.136\n* dual scan\n", False),   # shipped later
    ("4.3.137", "4.3.138", "## v4.3.138\n* dual scan\n## v4.3.137\n* x\n", False),
    ("4.3.136", "4.3.137", "## v4.3.136\n* dual scan\n", False),
])
def test_the_check_itself(since, app, log, ok):
    assert (problem(since, app, log) == "") is ok


def test_the_guide_and_section_31_name_no_version():
    guide = (ROOT / "docs" / "i1pro2_dual_scan.md").read_text(encoding="utf-8")
    assert "It is no longer a beta option." in guide
    spec = (ROOT / "docs" / "design" / "i1pro2_dual_scan.md").read_text(encoding="utf-8")
    part = spec[spec.index("### 31. "):spec.index("### 32. ")]
    named = {v for v in re.findall(r"4\.3\.\d+", part) if _numbers(v) >= LAST_WITH_BETA}
    assert not named, named
