"""No public docs picture shows a private path (2026-12-14).

29 pictures in docs/ showed the owner's user folder in a file field or a
title bar, some since August, and nothing noticed. ``scripts/check_doc_pictures.py``
reads every picture with tesseract; this runs it on the pictures changed since
the last release tag, and proves on a planted picture that it would catch one.

Skipped, with the reason, where tesseract is not installed (CI). Measured
2026-12-14 on the owner's Mac: all 522 docs pictures in 32 s, so the 40 to 63
pictures a release changes take a few seconds: everyday tier.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_doc_pictures as cdp  # noqa: E402

TESSERACT = cdp.find_tesseract()
needs_tesseract = pytest.mark.skipif(
    TESSERACT is None,
    reason="tesseract is not installed (brew install tesseract), so the docs "
           "pictures cannot be read; run scripts/check_doc_pictures.py where "
           "it is")


def _has_release_tag() -> bool:
    r = subprocess.run(["git", "describe", "--tags", "--abbrev=0", "--match",
                        "v[0-9]*"], cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8")
    return r.returncode == 0


def _picture_with(text: str, path: Path) -> Path:
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGB", (1400, 160), "white")
    font = ImageFont.load_default(size=48)
    ImageDraw.Draw(img).text((30, 50), text, fill="black", font=font)
    img.save(path)
    return path


@needs_tesseract
def test_the_pictures_changed_since_the_last_release_show_no_private_path():
    if not _has_release_tag():
        pytest.skip("no release tag in this checkout (shallow clone)")
    base = cdp.last_release_tag()
    paths = [ROOT / f for f in cdp.changed_pictures(base)]
    bad = cdp.check(paths, TESSERACT)
    assert not bad, (
        "these docs pictures show private text; retake or cover them:\n"
        + "\n".join(f"{p.relative_to(ROOT)}: {h}" for p, h in bad.items()))


@needs_tesseract
def test_a_planted_user_folder_is_caught(tmp_path, capsys):
    plant = _picture_with("Output: /Users/someone/x", tmp_path / "plant.png")
    assert cdp.main([str(plant)]) == 1
    out = capsys.readouterr().out
    assert "PRIVATE TEXT IN" in out and "/Users/" in out


@needs_tesseract
def test_the_author_in_the_footer_is_not_flagged(tmp_path):
    footer = _picture_with("Created by Sebastian Reiprich",
                           tmp_path / "footer.png")
    assert cdp.check([footer], TESSERACT, user="basti") == {}


@pytest.mark.parametrize("text", [
    "/Users/someone/x", "/home/ann/charts", "C:\\Users\\bob\\Desktop",
    "D:\\Users\\bob", "Claude", "ChromlQ-work/x", "ChromIQ-work",
    "/private/var/someuser/x",
])
def test_private_text_is_found(text):
    assert cdp.find_hits(text, user="someuser")


@pytest.mark.parametrize("text", [
    "Created by Sebastian Reiprich", "ChromIQ works out where",
    "C:\\Users\\<you>\\AppData\\Roaming", "/Users/<name>/Library",
    "someusers chart",
])
def test_public_text_is_not_flagged(text):
    assert cdp.find_hits(text, user="someuser") == []


def test_the_login_name_comes_from_the_environment(monkeypatch):
    monkeypatch.setenv("USER", "alice")
    assert cdp.find_hits("/tmp/alice/x", user=None)
    assert not cdp.find_hits("Alice in the footer", user=None)
