"""4.3.132: a picture whose own profile is ICC version 4 is proofed in its own
colours. ArgyllCMS reads only version 2, so an iPhone picture (Display P3,
version 4) was worked out as sRGB: strong colours looked duller than they are
and the out of gamut figure came out too low."""
from __future__ import annotations

import io
import struct
import subprocess
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageCms

from tests.argyll_env import argyll_tool, suite_bin
from workflow.icc_info import is_v4
from workflow.softproof_runner import resolve_source_profile

APPLE_P3 = Path("/System/Library/ColorSync/Profiles/Display P3.icc")
#: The Display P3 primaries, adapted to D50.
P3 = ((0.51512, 0.24120, -0.00105), (0.29198, 0.69225, 0.04189),
      (0.15710, 0.06657, 0.78407))
D50 = (0.9642, 1.0, 0.8249)
SRGB_CURVE = (2.4, 1 / 1.055, 0.055 / 1.055, 1 / 12.92, 0.04045)


class _Settings:
    def get(self, key, default=None):
        return str(suite_bin()) if key == "argyll_bin_path" else default


def _s15(*vals):
    return struct.pack(f">{len(vals)}i", *(round(v * 65536) for v in vals))


def _v4_profile(name: str = "Display P3", extra=(), pcs: bytes = b"XYZ ") -> bytes:
    """A version 4 profile of primaries, white and a parametric curve."""
    curve = struct.pack(">4sIHH", b"para", 0, 3, 0) + _s15(*SRGB_CURVE)
    text = name.encode("utf-16-be")
    tags = {b"desc": struct.pack(">4sIII2s2sII", b"mluc", 0, 1, 12, b"en", b"US",
                                 len(text), 28) + text,
            b"wtpt": b"XYZ \0\0\0\0" + _s15(*D50)}
    for sig, col in zip((b"rXYZ", b"gXYZ", b"bXYZ"), P3):
        tags[sig] = b"XYZ \0\0\0\0" + _s15(*col)
    for sig in (b"rTRC", b"gTRC", b"bTRC"):
        tags[sig] = curve
    for sig in extra:
        tags[sig] = b"mAB \0\0\0\0" + b"\0" * 24
    head = bytearray(128)
    head[8:12] = b"\x04\x00\x00\x00"
    head[12:24] = b"mntrRGB " + pcs
    head[36:40] = b"acsp"
    head[68:80] = _s15(*D50)
    table, body = struct.pack(">I", len(tags)), b""
    at = 132 + 12 * len(tags)
    for sig, data in tags.items():
        data += b"\0" * (-len(data) % 4)
        table += struct.pack(">4sII", sig, at + len(body), len(data))
        body += data
    out = bytes(head) + table + body
    return struct.pack(">I", len(out)) + out[4:]


def _picture(tmp_path: Path, icc: bytes) -> Path:
    img = tmp_path / "phone.jpg"
    Image.new("RGB", (4, 4), (255, 60, 20)).save(img, icc_profile=icc)
    return img


RGB = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 60, 20), (0, 200, 120),
       (128, 128, 128), (30, 30, 30), (250, 230, 40), (90, 20, 160), (255, 255, 255),
       (5, 5, 5), (12, 200, 250)]


def _argyll_lab(profile: Path) -> np.ndarray:
    """What ArgyllCMS works out for RGB with *profile* (relative)."""
    feed = "\n".join(" ".join(str(v / 255) for v in c) for c in RGB) + "\n"
    out = subprocess.run([str(argyll_tool("xicclu")), "-v0", "-ff", "-ir", "-pl",
                          str(profile)],
                         input=feed, capture_output=True, text=True,
                         encoding="utf-8", timeout=300)
    lab = [[float(v) for v in ln.split()[:3]] for ln in out.stdout.splitlines()
           if ln.strip()]
    assert len(lab) == len(RGB), out.stdout + out.stderr
    return np.array(lab)


def _lcms_lab(icc: bytes) -> np.ndarray:
    """The same, from the ORIGINAL version 4 profile, by Little CMS."""
    tr = ImageCms.buildTransform(
        ImageCms.ImageCmsProfile(io.BytesIO(icc)), ImageCms.createProfile("LAB"),
        "RGB", "LAB", renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC)
    img = Image.new("RGB", (len(RGB), 1))
    img.putdata(RGB)
    a = np.asarray(ImageCms.applyTransform(img, tr)).astype(float)[0]
    ab = np.where(a[:, 1:] > 127, a[:, 1:] - 256, a[:, 1:])
    return np.column_stack([a[:, 0] * 100 / 255, ab])


def _profiles():
    out = [pytest.param(_v4_profile(), id="made here")]
    if APPLE_P3.exists():
        out.append(pytest.param(APPLE_P3.read_bytes(), id="Apple's Display P3"))
    return out


@pytest.mark.parametrize("icc", _profiles())
def test_the_picture_is_read_in_its_own_colours(tmp_path, icc):
    prof, note = resolve_source_profile(_picture(tmp_path, icc), "embedded",
                                        _Settings(), tmp_path)
    assert prof.parent == tmp_path and prof.suffix == ".icc"   # cctiff's -i needs it
    assert not is_v4(prof)
    assert "v4" not in note and "sRGB" not in note
    mine, theirs = _argyll_lab(prof), _lcms_lab(icc)
    # Little CMS answers in 8 bit Lab here, so one step is 0.4 to 1
    assert np.abs(mine - theirs).max() < 1.0, (mine, theirs)
    # and it is not sRGB: pure red is far away from it
    srgb, _ = resolve_source_profile(tmp_path / "phone.jpg", "srgb", _Settings(), tmp_path)
    assert np.linalg.norm(mine[0] - _argyll_lab(srgb)[0]) > 10


def test_the_name_decides_nothing(tmp_path):
    """Not recognised as Display P3: the profile's own numbers are used."""
    a, _ = resolve_source_profile(_picture(tmp_path, _v4_profile("sRGB IEC61966-2.1")),
                                  "embedded", _Settings(), tmp_path)
    named = _argyll_lab(a)
    b, _ = resolve_source_profile(_picture(tmp_path, _v4_profile()), "embedded",
                                  _Settings(), tmp_path)
    assert np.allclose(named, _argyll_lab(b))


def test_a_v4_profile_chosen_by_hand_is_read_too(tmp_path):
    mine = tmp_path / "mine.icc"
    mine.write_bytes(_v4_profile())
    prof, note = resolve_source_profile(_picture(tmp_path, _v4_profile()), "custom",
                                        _Settings(), tmp_path, mine)
    assert prof != mine and not is_v4(prof) and "v4" not in note
    assert is_v4(mine)                     # the user's own file is not touched


@pytest.mark.parametrize("icc", [
    pytest.param(_v4_profile(extra=(b"A2B0",)), id="colour table"),
    pytest.param(_v4_profile(extra=(b"D2B0",)), id="D2B table"),
    pytest.param(_v4_profile(pcs=b"Lab "), id="Lab")])
def test_what_cannot_be_carried_over_exactly_stays_srgb(tmp_path, icc):
    prof, note = resolve_source_profile(_picture(tmp_path, icc), "embedded",
                                        _Settings(), tmp_path)
    assert prof.name == "sRGB.icm" and "v4" in note


def test_no_file_is_left_outside_the_work_folder(tmp_path, monkeypatch):
    import tempfile
    other = tmp_path / "temp"
    other.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(other))
    work = tmp_path / "work"
    work.mkdir()
    resolve_source_profile(_picture(tmp_path, _v4_profile()), "embedded", _Settings(), work)
    assert not list(other.iterdir())
