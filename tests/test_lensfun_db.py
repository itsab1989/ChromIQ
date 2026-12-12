"""The Lensfun lens database reader and its user-updatable layers
(workflow/lensfun_db.py, 4.3.105 Beta work).

No network, ever: every test runs with ``urllib.request.urlopen`` replaced by
one that fails, and the update tests hand ``update_database`` their own fetch.
"""
from __future__ import annotations

import io
import json
import math
import tarfile
from pathlib import Path

import pytest

from workflow import lensfun_db as LF

XML = b"""<lensdatabase version="2">
    <mount><name>Canon RF</name><compat>Canon EF</compat></mount>
    <camera><maker>Canon</maker><model>Canon EOS R5</model><mount>Canon RF</mount><cropfactor>1.0</cropfactor></camera>
    <camera><maker>Canon</maker><model>Canon EOS R7</model><mount>Canon RF</mount><cropfactor>1.6</cropfactor></camera>
    <camera><maker>Nikon Corporation</maker><model>Nikon Z 6</model><mount>Nikon Z</mount><cropfactor>1.0</cropfactor></camera>
    <lens>
        <maker>Canon</maker>
        <model>Canon RF 35mm F1.4 L VCM</model>
        <mount>Canon RF</mount>
        <cropfactor>1.0</cropfactor>
        <calibration>
            <distortion model="ptlens" focal="35" a="-4.32586e-05" b="-0.0209166" c="-0.0125218"/>
            <vignetting model="pa" focal="35" aperture="1.4" distance="10" k1="-2.1656" k2="2.4776" k3="-1.1682"/>
            <vignetting model="pa" focal="35" aperture="4" distance="10" k1="-0.6196" k2="0.4871" k3="-0.3188"/>
        </calibration>
    </lens>
    <lens>
        <maker>Canon</maker>
        <model>Canon RF 24-105mm F4 L IS USM</model>
        <mount>Canon RF</mount>
        <cropfactor>1.0</cropfactor>
        <calibration>
            <distortion model="poly3" focal="24" k1="-0.03"/>
            <distortion model="poly3" focal="50" k1="0.01"/>
            <distortion model="poly3" focal="105" k1="0.02"/>
        </calibration>
    </lens>
    <lens>
        <maker>Olympus</maker>
        <model>Olympus M.Zuiko Digital ED 12-40mm f/2.8 Pro</model>
        <mount>Micro 4/3 System</mount>
        <cropfactor>2.0</cropfactor>
        <aspect-ratio>4:3</aspect-ratio>
        <calibration>
            <distortion model="poly5" focal="12" k1="-0.05" k2="0.01"/>
        </calibration>
    </lens>
    <lens>
        <maker>Canon</maker>
        <model>Canon EF 50mm f/1.8 II</model>
        <mount>Canon EF</mount>
        <cropfactor>1.6</cropfactor>
        <calibration><distortion model="poly3" focal="50" k1="-0.004"/></calibration>
    </lens>
    <lens>
        <maker>Canon</maker>
        <model>Canon EF 50mm f/1.8 II</model>
        <mount>Canon EF</mount>
        <cropfactor>1.0</cropfactor>
        <calibration><distortion model="poly3" focal="50" k1="-0.006"/></calibration>
    </lens>
</lensdatabase>
"""


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    import urllib.request

    def refuse(*a, **k):
        raise AssertionError("a test reached the network")
    monkeypatch.setattr(urllib.request, "urlopen", refuse)


def _db(tmp_path, own: "dict[str, bytes] | None" = None, downloaded=None) -> LF.LensDatabase:
    root = tmp_path / "lensdb"
    for sub, files in (("own", own or {}), ("downloaded", downloaded or {})):
        (root / sub).mkdir(parents=True, exist_ok=True)
        for n, b in files.items():
            (root / sub / n).write_bytes(b)
    bundle = tmp_path / "bundle.tar.bz2"
    _tar(bundle, {"test.xml": XML})
    return LF.LensDatabase.load(root=root, bundled=bundle)


def _tar(path_or_none, files: "dict[str, bytes]", mode="w:bz2") -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode=mode) as tf:
        for n, b in files.items():
            ti = tarfile.TarInfo(n); ti.size = len(b)
            tf.addfile(ti, io.BytesIO(b))
    data = buf.getvalue()
    if path_or_none is not None:
        Path(path_or_none).write_bytes(data)
    return data


# ------------------------------------------------------------------ reading
def test_the_bundled_snapshot_is_the_real_database():
    db = LF.LensDatabase.load(root=Path("/nonexistent-chromiq-lensdb"))
    assert len(db.lenses) > 1500 and len(db.cameras) > 1000 and not db.problems
    m = db.match("RF35mm F1.4 L VCM", make="Canon", model="Canon EOS R5")
    assert m.ok and m.lens.model == "Canon RF 35mm F1.4 L VCM"


def test_the_bundled_snapshot_is_attributed():
    root = Path(__file__).resolve().parent.parent
    notices = (root / "THIRD-PARTY-NOTICES.md").read_text(encoding="utf-8")
    assert "## Lens database" in notices and "CC BY-SA 3.0" in notices
    assert "Lensfun" in (root / "NOTICE").read_text(encoding="utf-8")
    readme = (root / "data" / "lensfun" / "README.md").read_text(encoding="utf-8")
    import hashlib
    digest = hashlib.sha256((root / "data" / "lensfun" / "version_2.tar.bz2").read_bytes()).hexdigest()
    assert digest in readme, "README.md must name the bundled archive's SHA-256"
    for spec in ("ChromIQ.spec", "ChromIQWin.spec", "ChromIQLinux.spec"):
        assert "('data/lensfun', 'data/lensfun')" in (root / spec).read_text(encoding='utf-8'), spec


def test_a_file_with_a_doctype_is_never_parsed(tmp_path):
    evil = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><lensdatabase/>'
    db = _db(tmp_path, own={"evil.xml": evil})
    assert any("evil.xml" in p for p in db.problems)


def test_a_broken_own_file_does_not_stop_the_rest(tmp_path):
    db = _db(tmp_path, own={"broken.xml": b"<lensdatabase><lens>"})
    assert db.problems and db.match("RF35mm F1.4 L VCM").ok


# ------------------------------------------------------------------ matching
@pytest.mark.parametrize("exif, want", [
    ("RF35mm F1.4 L VCM", "Canon RF 35mm F1.4 L VCM"),          # Canon's EXIF spelling
    ("Canon RF 35mm F1.4 L VCM", "Canon RF 35mm F1.4 L VCM"),
    ("OLYMPUS M.12-40mm F2.8", "Olympus M.Zuiko Digital ED 12-40mm f/2.8 Pro"),
    ("RF24-105mm F4 L IS USM", "Canon RF 24-105mm F4 L IS USM"),
])
def test_exif_lens_names_find_their_database_lens(tmp_path, exif, want):
    m = _db(tmp_path).match(exif)
    assert m.ok and m.lens.model == want


def test_every_number_must_agree(tmp_path):
    """A 35 mm f/1.8 is not the 35 mm f/1.4, however many words agree."""
    m = _db(tmp_path).match("RF35mm F1.8 MACRO IS STM")
    assert not m.ok and m.reason == "lens-not-in-database"


def test_no_lens_name_no_match(tmp_path):
    assert _db(tmp_path).match("").reason == "no-lens-name"


def test_the_calibration_must_cover_the_cameras_frame(tmp_path):
    """Two calibrations of the EF 50 mm f/1.8 II: on a full-frame body the
    full-frame one (a crop-sensor calibration does not reach the corners);
    on a 1.6 body the one closest to its crop."""
    db = _db(tmp_path)
    assert db.match("EF50mm f/1.8 II", make="Canon", model="Canon EOS R5").lens.crop == 1.0
    assert db.match("EF50mm f/1.8 II", make="Canon", model="Canon EOS R7").lens.crop == 1.6


def test_cameras_are_found_by_their_exif_names(tmp_path):
    db = _db(tmp_path)
    assert db.find_camera("NIKON CORPORATION", "NIKON Z 6").model == "Nikon Z 6"
    assert db.find_camera("Canon", "Canon EOS R5").crop == 1.0
    assert db.find_camera("Canon", "Canon EOS R99") is None


# ------------------------------------------------------- the data on a photo
def test_distortion_between_calibrated_focal_lengths_is_interpolated(tmp_path):
    lens = _db(tmp_path).match("RF24-105mm F4 L IS USM").lens
    assert lens.distortion_at(50) == ("poly3", {"k1": 0.01}, "exact")
    name, p, how = lens.distortion_at(37)
    assert how == "interpolated" and p["k1"] == pytest.approx(-0.03 + 0.5 * 0.04)
    assert lens.distortion_at(200)[2] == "nearest"


def test_vignetting_at_a_calibrated_point_is_that_point(tmp_path):
    lens = _db(tmp_path).match("RF35mm F1.4 L VCM").lens
    assert lens.vignetting_at(35, 4, 10) == (-0.6196, 0.4871, -0.3188)
    k = lens.vignetting_at(35, 2.8, 10)            # between f/1.4 and f/4
    assert -2.1656 < k[0] < -0.6196


def test_on_the_calibration_sensor_the_unit_is_half_the_short_side(tmp_path):
    """Lensfun 0.3 lfModifier: same crop and aspect as the calibration, so
    r = 1 is half the shorter side, and the ptlens formula applies as is."""
    lens = _db(tmp_path).match("RF35mm F1.4 L VCM").lens
    m, how = LF.radial_model_for(lens, 35, 6000, 4000, 1.0)
    assert how == "exact" and m.unit == pytest.approx(2000.0, rel=1e-3)
    a, b, c = -4.32586e-05, -0.0209166, -0.0125218
    x, _ = m.forward(m.centre[0] + m.unit, m.centre[1])
    assert (x - m.centre[0]) / m.unit == pytest.approx(1.0)
    x, _ = m.forward(m.centre[0] + m.unit / 2, m.centre[1])
    r = 0.5
    assert (x - m.centre[0]) / m.unit == pytest.approx(r * (a * r**3 + b * r**2 + c * r + 1 - a - b - c))


def test_another_sensor_sees_the_same_lens_at_the_same_place(tmp_path):
    """Lensfun's coordinate_correction: a full-frame calibration on a 1.6
    crop body. The same physical sensor position gets the same stretch."""
    lens = _db(tmp_path).match("RF35mm F1.4 L VCM").lens
    ff, _ = LF.radial_model_for(lens, 35, 6000, 4000, 1.0)
    crop, _ = LF.radial_model_for(lens, 35, 6000, 4000, 1.6)
    # Lensfun: NormScale = 2/size * (1/sqrt(ar^2+1)) * (cal crop / crop) * sqrt(cal ar^2+1)
    corr = 1 / math.sqrt(1.5**2 + 1) * 1.0 / 1.6 * math.sqrt(1.5**2 + 1)
    assert crop.unit == pytest.approx(4000 / 2 / corr, rel=1e-3)
    # a point 10 mm from the centre on each sensor (36 mm wide = 6000 px on FF)
    px_ff = 10 * 6000 / 36; px_crop = 10 * 6000 / (36 / 1.6)
    sff = ff.factor(px_ff / ff.unit); scrop = crop.factor(px_crop / crop.unit)
    assert sff == pytest.approx(scrop, rel=1e-9)


def test_a_4_3_calibration_on_a_4_3_photo(tmp_path):
    lens = _db(tmp_path).match("OLYMPUS M.12-40mm F2.8").lens
    m, _ = LF.radial_model_for(lens, 12, 5184, 3888, 2.0)
    assert m.unit == pytest.approx(3888 / 2, rel=2e-3)
    assert m.coeffs[2] == pytest.approx(-0.05) and m.coeffs[4] == pytest.approx(0.01)


def test_vignetting_is_one_in_the_middle_and_falls_to_the_corners(tmp_path):
    lens = _db(tmp_path).match("RF35mm F1.4 L VCM").lens
    g = LF.vignetting_for(lens, 35, 1.4, 6000, 4000, 1.0, distance=10)
    assert float(g(2999.5, 1999.5)) == pytest.approx(1.0)
    # r = 1 is half the calibration DIAGONAL: the corner is -2.1656+2.4776-1.1682
    # (Lensfun: the corner pixel's centre is r = 1)
    assert float(g(0, 0)) == pytest.approx(1 - 2.1656 + 2.4776 - 1.1682, rel=1e-3)


# ------------------------------------------------------------------- layers
def test_own_beats_downloaded_beats_bundled(tmp_path):
    def one(k1, model="Canon RF 35mm F1.4 L VCM"):
        return (f'<lensdatabase version="2"><lens><maker>Canon</maker><model>{model}</model>'
                f'<mount>Canon RF</mount><cropfactor>1.0</cropfactor><calibration>'
                f'<distortion model="poly3" focal="35" k1="{k1}"/></calibration></lens>'
                f'</lensdatabase>').encode()
    db = _db(tmp_path, downloaded={"a.xml": one(-0.01)})
    lens = db.match("RF35mm F1.4 L VCM").lens
    assert lens.origin == "downloaded" and lens.distortion[0][2]["k1"] == -0.01
    db = _db(tmp_path, downloaded={"a.xml": one(-0.01)}, own={"mine.xml": one(-0.02)})
    lens = db.match("RF35mm F1.4 L VCM").lens
    assert lens.origin == "own: mine.xml" and lens.distortion[0][2]["k1"] == -0.02


# ------------------------------------------------------------------ updating
def _real_archive() -> bytes:
    return LF.bundled_archive().read_bytes()


def _fetcher(versions, archive, calls):
    def fetch(url, limit):
        calls.append(url)
        if url.endswith("versions.json"):
            if isinstance(versions, Exception):
                raise versions
            return json.dumps(versions).encode()
        if isinstance(archive, Exception):
            raise archive
        return archive
    return fetch


def test_an_update_downloads_from_lensfun_only_and_installs(tmp_path):
    calls = []
    r = LF.update_database(root=tmp_path, fetch=_fetcher([1796650163, [1, 2], ["https://mirror.example/"]],
                                                         _real_archive(), calls))
    assert r.ok and r.code == "updated" and r.lenses > 1500
    assert calls == [LF.BASE_URL + "versions.json", LF.BASE_URL + "version_2.tar.bz2"]
    assert LF.installed_timestamp(tmp_path) == 1796650163
    src = json.loads((tmp_path / "downloaded" / "source.json").read_text(encoding="utf-8"))
    assert "CC BY-SA 3.0" in src["licence"] and len(src["sha256"]) == 64
    db = LF.LensDatabase.load(root=tmp_path)
    assert any(l.startswith("downloaded (15") for l in db.layers)


def test_an_update_keeps_the_copy_before_it(tmp_path):
    LF.update_database(root=tmp_path, fetch=_fetcher([100, [2], []], _real_archive(), []))
    r = LF.update_database(root=tmp_path, fetch=_fetcher([200, [2], []], _real_archive(), []))
    assert r.code == "updated"
    assert (tmp_path / "downloaded.previous" / "timestamp.txt").read_text(encoding="utf-8") == "100"
    assert LF.installed_timestamp(tmp_path) == 200


def test_nothing_newer_means_nothing_downloaded(tmp_path):
    LF.update_database(root=tmp_path, fetch=_fetcher([100, [2], []], _real_archive(), []))
    calls = []
    r = LF.update_database(root=tmp_path, fetch=_fetcher([100, [2], []], _real_archive(), calls))
    assert r.ok and r.code == "up-to-date" and len(calls) == 1


@pytest.mark.parametrize("versions, archive, code", [
    (OSError("no route"), b"", "offline"),
    ({"not": "a list"}, b"", "bad-answer"),
    ([300, [1, 3], []], b"", "bad-answer"),                      # no version 2
    ([300, [2], []], OSError("cut"), "offline"),
    ([300, [2], []], b"this is not an archive", "bad-archive"),
])
def test_a_failed_update_changes_nothing(tmp_path, versions, archive, code):
    LF.update_database(root=tmp_path, fetch=_fetcher([100, [2], []], _real_archive(), []))
    before = sorted(p.name for p in (tmp_path / "downloaded").iterdir())
    r = LF.update_database(root=tmp_path, fetch=_fetcher(versions, archive, []))
    assert not r.ok and r.code == code
    assert LF.installed_timestamp(tmp_path) == 100
    assert sorted(p.name for p in (tmp_path / "downloaded").iterdir()) == before
    assert not (tmp_path / "downloaded.new").exists()


def test_an_archive_with_too_few_lenses_is_not_installed(tmp_path):
    arc = _tar(None, {"one.xml": XML})
    r = LF.update_database(root=tmp_path, fetch=_fetcher([300, [2], []], arc, []))
    assert not r.ok and r.code == "bad-archive" and not (tmp_path / "downloaded").exists()


def test_archive_members_are_read_never_extracted():
    """Paths with folders, links, odd names: only flat *.xml names are read,
    and nothing is written anywhere by reading."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:bz2") as tf:
        for name, data in (("../../evil.xml", XML), ("version_2/ok.xml", XML),
                           ("notes.txt", b"x"), (".hidden.xml", XML)):
            ti = tarfile.TarInfo(name); ti.size = len(data); tf.addfile(ti, io.BytesIO(data))
        ln = tarfile.TarInfo("link.xml"); ln.type = tarfile.SYMTYPE; ln.linkname = "/etc/passwd"
        tf.addfile(ln)
    files = LF._xml_from_archive(buf.getvalue())
    # "../../evil.xml" is read by its base name only (in memory), never written
    assert set(files) == {"evil.xml", "ok.xml"}


def test_the_network_fetch_refuses_any_other_address():
    with pytest.raises(ValueError):
        LF._fetch("https://example.com/version_2.tar.bz2", 100)


def test_the_folder_follows_the_presets_and_can_be_overridden(monkeypatch, tmp_path):
    from core import platform_paths as pp
    monkeypatch.setenv(pp.LENS_DB_DIR_ENV, str(tmp_path / "x"))
    assert pp.lens_database_dir() == tmp_path / "x"
    monkeypatch.delenv(pp.LENS_DB_DIR_ENV)
    assert pp.lens_database_dir() == pp.presets_dir().parent / "lensfun"


# ------------------------------------------------- review round 1 (findings)
@pytest.fixture(scope="module")
def real_db():
    return LF.LensDatabase.load(root=Path("/nonexistent-chromiq-lensdb"))


def test_the_lens_maker_in_the_exif_is_respected(real_db):
    """Finding 1: a Tamron 17-50 f/2.8 must not become the Sigma one."""
    m = real_db.match("17-50mm F2.8", lens_make="TAMRON", make="NIKON CORPORATION",
                      model="NIKON D7000")
    assert m.ok and m.lens.maker == "Tamron"


def test_without_a_lens_maker_a_close_second_makes_it_ambiguous(real_db):
    m = real_db.match("17-50mm F2.8", make="NIKON CORPORATION", model="NIKON D7000")
    assert m.ambiguous and m.others


def test_a_newer_version_is_not_the_older_lens(real_db):
    """Finding 2: the III is not in the database; the first version must not
    stand in for it. The II is, and is found."""
    assert not real_db.match("EF70-200mm f/2.8L IS III USM").ok
    assert real_db.match("EF70-200mm f/2.8L IS II USM").lens.model == \
        "Canon EF 70-200mm f/2.8L IS II USM"


@pytest.mark.parametrize("exif, kw, want", [
    ("50mm F1.4 DG HSM | Art 014", {"lens_make": "SIGMA"}, "Sigma 50mm f/1.4 DG HSM [A]"),
    ("EF50mm f/1.8 II", {"make": "Canon", "model": "Canon EOS 5D Mark II"}, "Canon EF 50mm f/1.8 MkII"),
])
def test_spellings_that_differ_from_the_database(real_db, exif, kw, want):
    """Finding 3 and what followed: Sigma's year code and Art/[A], Canon's
    "II" and the database's "MkII"."""
    assert real_db.match(exif, **kw).lens.model == want


def test_numbers_compare_as_numbers():
    assert LF._tokens("24.0-70.0 mm f/2.8") == LF._tokens("24-70mm F2.8")


def test_a_weak_match_is_no_match(real_db):
    """0.6 let a Yongnuo stand in for a Canon; the threshold is MIN_SCORE."""
    m = real_db.match("EF50mm f/1.8 II", make="Canon", model="Canon EOS 5D Mark II")
    assert m.lens.maker == "Canon"
    assert real_db.match("XY 50mm f/1.8 Q").reason in ("no-close-match", "lens-not-in-database")


def test_utf16_xml_is_refused(tmp_path):
    """Finding 8: in UTF-16 "<!ENTITY" is not those bytes."""
    evil = '<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE x [<!ENTITY a "b">]><lensdatabase/>'
    db = _db(tmp_path, own={"u16.xml": evil.encode("utf-16")})
    assert any("u16.xml" in p for p in db.problems)


def test_a_doctype_after_a_long_comment_is_refused(tmp_path):
    late = b"<!--" + b" " * 10000 + b"--><!DOCTYPE x><lensdatabase/>"
    db = _db(tmp_path, own={"late.xml": late})
    assert any("late.xml" in p for p in db.problems)


def test_an_answer_from_another_address_is_refused(monkeypatch):
    """Finding 9: redirects are not followed, and the final address is
    checked again."""
    import urllib.request

    class Resp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def geturl(self): return "http://elsewhere.example/version_2.tar.bz2"
        def read(self, n): return b"x"

    class Opener:
        def open(self, req, timeout=None): return Resp()
    monkeypatch.setattr(urllib.request, "build_opener", lambda *h: Opener())
    with pytest.raises(ValueError):
        LF._fetch(LF.BASE_URL + "version_2.tar.bz2", 100)


def test_a_broken_connection_is_offline_not_a_crash(tmp_path):
    import http.client

    def fetch(url, limit):
        raise http.client.IncompleteRead(b"")
    r = LF.update_database(root=tmp_path, fetch=fetch)
    assert not r.ok and r.code == "offline"
