#!/usr/bin/env python3
"""Read every public docs picture with OCR and fail on a private path in it.

    python scripts/check_doc_pictures.py            # pictures changed since the last release tag
    python scripts/check_doc_pictures.py --all      # every picture under docs/ and in README.md
    python scripts/check_doc_pictures.py --base v4.3.100
    python scripts/check_doc_pictures.py some.png other.png   # just these files

Why (2026-12-14): 29 pictures in docs/ showed the owner's user folder
("/Users/<login>/...") in a file field or a title bar, some of them since
August, and nothing noticed. This reads the text in each picture with
tesseract and refuses:

* a user folder of anyone: ``/Users/``, ``/home/``, ``C:\\Users``, ``\\Users\\``;
* the current login name (from the environment, never written here) when it
  is part of a path, e.g. ``/<login>`` or ``<login>/``. The author's name in
  the app's footer ("Created by Sebastian Reiprich") is public and is not a
  path, so it is not flagged;
* ``claude`` in any case;
* ``ChromIQ-work`` (OCR often reads ChromIQ as ChromlQ, so both spellings).

Exit 0 when nothing matched, 1 with every file and the text that matched, 2
when tesseract is not installed (``/opt/homebrew/bin/tesseract`` or on PATH).
"""
from __future__ import annotations

import argparse
import getpass
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PICTURE_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".webp")
OCR_TIMEOUT_S = 120


def find_tesseract() -> str | None:
    """tesseract from Homebrew's place or from PATH, else None."""
    brew = Path("/opt/homebrew/bin/tesseract")
    if brew.is_file():
        return str(brew)
    return shutil.which("tesseract")


def login_name() -> str:
    """The current login name, from the environment."""
    for var in ("USER", "LOGNAME", "USERNAME"):
        if os.environ.get(var):
            return os.environ[var]
    try:
        return getpass.getuser()
    except Exception:  # noqa: BLE001 - no name means no name check
        return ""


#: A user folder followed by a placeholder (``C:\\Users\\<you>\\AppData``,
#: ``/Users/<name>/``) is help text naming nobody, so it is allowed.
_NOT_PLACEHOLDER = r"(?!\s?[<«‹])"


def patterns(user: str | None = None) -> list[tuple[str, re.Pattern]]:
    """(label, regex) pairs; every regex ignores case, as OCR does not keep it."""
    out = [
        ("/Users/", re.compile(rf"/\s?users\s?/{_NOT_PLACEHOLDER}", re.I)),
        ("/home/", re.compile(rf"/\s?home\s?/{_NOT_PLACEHOLDER}", re.I)),
        ("C:\\Users", re.compile(rf"[a-z]:\s?\\\s?users\s?(?!\\\s?[<«‹])",
                                  re.I)),
        ("\\Users\\", re.compile(rf"\\\s?users\s?\\{_NOT_PLACEHOLDER}",
                                  re.I)),
        ("claude", re.compile(r"claude", re.I)),
        ("ChromIQ-work", re.compile(r"chrom[il1|!]q\s?[-_~\u2010-\u2014]\s?work",
                                    re.I)),
    ]
    user = login_name() if user is None else user
    if user:
        u = re.escape(user)
        out.append((f"login name '{user}' in a path",
                    re.compile(rf"[/\\]\s?{u}\b|\b{u}\s?[/\\]", re.I)))
    return out


def find_hits(text: str, user: str | None = None) -> list[str]:
    """Every match in ``text`` as ``label: 'the line it was found in'``."""
    hits = []
    for line in text.splitlines():
        for label, rx in patterns(user):
            if rx.search(line):
                hits.append(f"{label}: {line.strip()!r}")
    return hits


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True,
                          text=True, encoding="utf-8", check=True).stdout


def last_release_tag() -> str:
    return _git("describe", "--tags", "--abbrev=0", "--match",
                "v[0-9]*").strip()


def readme_pictures() -> set[str]:
    """Local pictures README.md links to, as repository paths."""
    readme = ROOT / "README.md"
    if not readme.is_file():
        return set()
    text = readme.read_text(encoding="utf-8")
    refs = re.findall(r"(?:\]\(|src=[\"'])([^)\"'\s]+)", text)
    out = set()
    for ref in refs:
        if "://" in ref or not ref.lower().endswith(PICTURE_SUFFIXES):
            continue
        out.add(ref.lstrip("./"))
    return out


def is_public_picture(rel: str, readme: set[str]) -> bool:
    return rel.lower().endswith(PICTURE_SUFFIXES) and (
        rel.startswith("docs/") or rel in readme)


def all_pictures() -> list[str]:
    readme = readme_pictures()
    files = _git("ls-files").split("\n")
    files += _git("ls-files", "--others", "--exclude-standard").split("\n")
    return sorted({f for f in files if f and is_public_picture(f, readme)
                   and (ROOT / f).is_file()})


def changed_pictures(base: str) -> list[str]:
    """Public pictures that differ from ``base``: commits since it, staged
    and unstaged edits, and new files git does not ignore."""
    readme = readme_pictures()
    files = set(_git("diff", "--name-only", base).split("\n"))
    files |= set(_git("ls-files", "--others", "--exclude-standard").split("\n"))
    return sorted(f for f in files if f and is_public_picture(f, readme)
                  and (ROOT / f).is_file())


def ocr(tesseract: str, path: Path) -> str:
    """The text tesseract reads in ``path`` (sparse text mode, as screenshots
    are). A format tesseract refuses is converted to PNG with Pillow first."""
    env = dict(os.environ, OMP_THREAD_LIMIT="1")
    r = subprocess.run([tesseract, str(path), "-", "--psm", "11"],
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=OCR_TIMEOUT_S, env=env)
    if r.returncode == 0:
        return r.stdout
    from PIL import Image
    with tempfile.TemporaryDirectory(prefix="chromiq-ocr-") as tmp:
        png = Path(tmp) / "picture.png"
        Image.open(path).convert("RGB").save(png)
        r = subprocess.run([tesseract, str(png), "-", "--psm", "11"],
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=OCR_TIMEOUT_S, env=env,
                           check=True)
        return r.stdout


def check(paths: list[Path], tesseract: str, user: str | None = None
          ) -> dict[Path, list[str]]:
    """{picture: hits} for every picture with at least one hit."""
    workers = max(1, min(8, (os.cpu_count() or 2) // 2))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        texts = list(pool.map(lambda p: ocr(tesseract, p), paths))
    out = {}
    for p, text in zip(paths, texts):
        hits = find_hits(text, user)
        if hits:
            out[p] = hits
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("files", nargs="*", type=Path,
                    help="check only these pictures")
    ap.add_argument("--all", action="store_true",
                    help="every picture under docs/ and in README.md")
    ap.add_argument("--base", help="compare with this ref instead of the "
                                   "last release tag")
    a = ap.parse_args(argv)
    tesseract = find_tesseract()
    if not tesseract:
        print("tesseract is not installed (brew install tesseract): "
              "no picture was checked")
        return 2
    if a.files:
        paths = [p.resolve() for p in a.files]
        what = "the pictures given"
    elif a.all:
        paths = [ROOT / f for f in all_pictures()]
        what = "every docs picture"
    else:
        base = a.base or last_release_tag()
        paths = [ROOT / f for f in changed_pictures(base)]
        what = f"the docs pictures changed since {base}"
    bad = check(paths, tesseract)
    for p, hits in bad.items():
        try:
            shown = p.relative_to(ROOT)
        except ValueError:
            shown = p
        print(f"PRIVATE TEXT IN {shown}")
        for h in hits:
            print(f"    {h}")
    print(f"{len(paths)} picture(s) checked ({what}), {len(bad)} with "
          "private text")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
