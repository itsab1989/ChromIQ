# SPDX-License-Identifier: AGPL-3.0-or-later
"""The USB serial number of an instrument fits into the memory reserved for it.

On Windows and Linux the vendored ArgyllCMS drivers (usbio_w0.c, usbio_lx.c,
hidio.c) ask icmUTF16toUTF8() for the size, reserve exactly that many bytes and
let it write the text. ArgyllCMS's own function counts the closing zero;
ChromIQ's stand-in did not until 4.3.142, so one byte was written behind the
reserved memory.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / "native" / "chartread_helper"

PROGRAM = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "chromiq_utf_compat.h"

static int check(icmUTF16 *in, const char *want) {
	size_t need = icmUTF16toUTF8(NULL, NULL, in);
	size_t room = strlen(want) + 1;
	unsigned char *out = malloc(room + 8);
	size_t i, wrote;
	int bad = 0;

	memset(out, 0xAA, room + 8);
	wrote = icmUTF16toUTF8(NULL, out, in);
	if (need != room || wrote != room) {
		printf("%s: asked for %zu, wrote %zu, needs %zu\n", want, need, wrote, room);
		bad = 1;
	}
	if (memcmp(out, want, room) != 0) {
		printf("%s: other text\n", want);
		bad = 1;
	}
	for (i = room; i < room + 8; i++)
		if (out[i] != 0xAA) {
			printf("%s: wrote behind its end\n", want);
			bad = 1;
		}
	free(out);
	return bad;
}

int main(void) {
	icmUTF16 empty[] = { 0 };
	icmUTF16 plain[] = { '1', '0', '9', '8', '3', '7', '6', 0 };
	icmUTF16 two[] = { 'A', 0x00E9, 0 };
	icmUTF16 three[] = { 0x20AC, 'x', 0 };
	icmUTF16 four[] = { 0xD83D, 0xDE00, 0 };
	int bad = 0;

	bad += check(empty, "");
	bad += check(plain, "1098376");
	bad += check(two, "A\xC3\xA9");
	bad += check(three, "\xE2\x82\xACx");
	bad += check(four, "\xF0\x9F\x98\x80");
	return bad ? 1 : 0;
}
"""


def test_the_size_counts_the_closing_zero(tmp_path):
    cc = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
    if cc is None:
        pytest.skip("no C compiler on this machine")
    src = tmp_path / "serial_size.c"
    src.write_text(PROGRAM, encoding="utf-8")
    exe = tmp_path / "serial_size"
    built = subprocess.run(
        [cc, "-I", str(HELPER), "-o", str(exe), str(src), str(HELPER / "chromiq_utf_compat.c")],
        capture_output=True, text=True, encoding="utf-8", timeout=300)
    assert built.returncode == 0, built.stderr
    ran = subprocess.run([str(exe)], capture_output=True, text=True, encoding="utf-8", timeout=300)
    assert ran.returncode == 0, ran.stdout


def test_argyll_itself_counts_the_closing_zero():
    """The reason for the rule above: the original says so."""
    text = (ROOT / "native/argyll/icc/icc_util.c").read_text(encoding="utf-8", errors="replace")
    head = text.split("size_t icmUTF16toUTF8(", 1)[0][-600:]
    assert "Return resulting size in bytes including nul" in head
