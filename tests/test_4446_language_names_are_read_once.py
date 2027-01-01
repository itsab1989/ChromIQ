"""Preferences read 13 whole catalogs for their names at every opening
(150 ms). The names are kept since 4.3.146, each for its file's date and size,
so a language added, changed or removed while ChromIQ runs is still noticed."""
from __future__ import annotations

import json
import os

from core import i18n


def _write(path, name):
    path.write_text(json.dumps({"@language_name": name, "Close": "x"}),
                    encoding="utf-8")


def test_read_once_and_again_when_a_file_changes(tmp_path, monkeypatch):
    user = tmp_path / "i18n"
    user.mkdir()
    monkeypatch.setattr(i18n, "user_i18n_dir", lambda: user)
    monkeypatch.setattr(i18n, "_names_read", {})
    read = []
    load = json.load
    monkeypatch.setattr(i18n.json, "load", lambda f: read.append(f.name) or load(f))

    first = i18n.available_languages()
    assert len(read) == len(first) - 1 >= 12        # English has no catalog
    read.clear()
    assert i18n.available_languages() == first and read == []

    _write(user / "tlh.json", "tlhIngan Hol")       # added
    assert dict(i18n.available_languages())["tlh"] == "tlhIngan Hol"
    assert len(read) == 1
    _write(user / "tlh.json", "Klingon")            # another size
    assert dict(i18n.available_languages())["tlh"] == "Klingon"
    _write(user / "tlh.json", "klinGON")            # same size, another date
    os.utime(user / "tlh.json", ns=(1, 1))
    assert dict(i18n.available_languages())["tlh"] == "klinGON"
    _write(user / "de.json", "Deitsch")             # the user's wins
    assert dict(i18n.available_languages())["de"] == "Deitsch"
    (user / "de.json").unlink()
    (user / "tlh.json").unlink()
    assert i18n.available_languages() == first


def test_a_broken_catalog_is_listed_by_its_code_as_before(tmp_path, monkeypatch):
    user = tmp_path / "i18n"
    user.mkdir()
    (user / "xx.json").write_text("{", encoding="utf-8")
    monkeypatch.setattr(i18n, "user_i18n_dir", lambda: user)
    for _ in range(2):
        assert dict(i18n.available_languages())["xx"] == "xx"
    _write(user / "xx.json", "Mended")
    assert dict(i18n.available_languages())["xx"] == "Mended"
