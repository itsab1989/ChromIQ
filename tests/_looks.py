"""Another look (Light, Dark, Neutral) stood in for during a test.

Ten window modules take ``resolve_mode`` or ``active_mode`` from ``ui.theme``
by name when they are first imported. Imported while the stand-in was there,
such a module kept it for the rest of the worker, and a window test of a later
file got the wrong look. So they are imported before anything is stood in for.
"""
from __future__ import annotations

import functools
import importlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_TAKES = re.compile(r"^from ui\.theme import (?:\([^)]*|.*)\b(?:resolve_mode|active_mode)\b",
                    re.M)


@functools.lru_cache(maxsize=None)
def the_modules_that_take_the_look() -> "tuple[str, ...]":
    """Imported, once per worker."""
    names = tuple(
        ".".join(p.relative_to(ROOT).with_suffix("").parts)
        for p in sorted((ROOT / "ui").rglob("*.py"))
        if _TAKES.search(p.read_text(encoding="utf-8")))
    for name in names:
        importlib.import_module(name)
    return names


def stand_in(monkeypatch, mode: str) -> None:
    """*mode* is on screen, and is what the settings name."""
    from ui import theme
    the_modules_that_take_the_look()
    monkeypatch.setattr(theme, "active_mode", lambda *_a: mode)
    monkeypatch.setattr(theme, "resolve_mode", lambda _s: mode)
