"""Issue 229: a profile built by ChromIQ's own engine said "Apple" as its
primary platform on Windows and Linux too."""
import hashlib
import struct
from datetime import datetime, timezone

import numpy as np
import pytest

from workflow.profile_engine import icc_writer


def _small_profile(monkeypatch, version, platform) -> bytes:
    monkeypatch.setattr(icc_writer.sys, "platform", platform)
    g = 3
    axes = [np.linspace(0, 1, g)] * 3
    mesh = np.stack([m.ravel() for m in np.meshgrid(*axes, indexing="ij")], 1)
    lab = np.stack([mesh[:, 0] * 100, mesh[:, 1] * 40 - 20,
                    mesh[:, 2] * 40 - 20], 1)
    a2b = icc_writer.make_mft2(3, 3, g, icc_writer.lab_to_u16(lab))
    b2a = icc_writer.make_mft2(3, 3, g, icc_writer.device_to_u16(mesh))
    spec = icc_writer.ProfileSpec(
        n_channels=3, description="tiny", color_rep="iRGB_XYZ",
        version=version, timestamp=datetime(2026, 12, 30, tzinfo=timezone.utc))
    return icc_writer.assemble_profile(spec, {"A2B0": a2b, "B2A0": b2a})


@pytest.mark.parametrize("platform, want", [
    ("win32", b"MSFT"), ("darwin", b"APPL"), ("linux", b"*nix")])
def test_the_signature_is_the_one_argyllcms_writes(platform, want):
    assert icc_writer.platform_sig(platform) == want


@pytest.mark.parametrize("version", [(2, 2), (4, 4)])
@pytest.mark.parametrize("platform, want", [
    ("win32", b"MSFT"), ("darwin", b"APPL"), ("linux", b"*nix")])
def test_the_written_header_names_the_system(monkeypatch, version, platform, want):
    icc = _small_profile(monkeypatch, version, platform)
    assert icc[36:40] == b"acsp"
    assert icc[40:44] == want
    assert struct.unpack(">I", icc[:4])[0] == len(icc)
    if version[0] >= 4:                    # the v4 profile ID still fits
        z = bytearray(icc)
        z[44:48] = z[64:68] = b"\0" * 4
        z[84:100] = b"\0" * 16
        assert icc[84:100] == hashlib.md5(bytes(z)).digest()


def test_nothing_but_the_platform_differs(monkeypatch):
    a = bytearray(_small_profile(monkeypatch, (2, 2), "win32"))
    b = bytearray(_small_profile(monkeypatch, (2, 2), "darwin"))
    a[40:44] = b[40:44] = b"\0" * 4
    assert a == b
