"""Split one CGATS data row the way ArgyllCMS reads it: a double-quoted value is ONE field.

ArgyllCMS writes every string field quoted (``1 "A1" 100.0 ...``) and its CGATS reader takes a
quoted value whole, spaces and all. A chart whose Strip or Patch pattern puts a space inside a
patch name therefore carries rows like ``1 "0 22" 100.0 ...``, which Argyll reads as three
fields and ``str.split()`` as four, shifting every column after the name (crismi2, issue #129,
2026-12-05: the i1iO table lost every reading of such a chart).

``split_row`` is a drop-in for ``line.split()`` on a data row: for any line without a quoted
value that contains whitespace it returns exactly what ``line.split()`` returns (quotes kept,
so callers that ``.strip('"')`` a field go on working), which keeps every chart with ordinary
names byte-identical. Only a quoted value with whitespace inside stays one field.
"""
from __future__ import annotations

import re

# A field is a run of: a complete quoted value, or non-space non-quote characters, or a lone
# quote that never closes (then it splits as str.split would).
_FIELD = re.compile(r'(?:"[^"]*"|[^\s"]+|")+')


def split_row(line: str) -> "list[str]":
    """The fields of one CGATS data row; a quoted value with spaces inside is one field."""
    if '"' not in line:
        return line.split()
    return _FIELD.findall(line)


def unquote(field: str) -> str:
    """A field without its surrounding double quotes (``'"0 22"'`` -> ``'0 22'``)."""
    return field.strip('"')
