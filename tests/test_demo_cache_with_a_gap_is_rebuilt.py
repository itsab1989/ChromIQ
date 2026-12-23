# SPDX-License-Identifier: AGPL-3.0-or-later
"""The stored demo projects are used only while every file of them is still there: macOS deletes
unused files in the temp folder one by one (23 Dec 2026: three profiles gone, a red gate)."""
from __future__ import annotations

from tests.conftest import _demo_cache_is_whole, _list_demo_files


def _stored(tmp_path):
    tree = tmp_path / "key"
    (tree / "Demo/runs/run1").mkdir(parents=True)
    (tree / "Demo/runs/run1/Demo.icc").write_bytes(b"icc")
    (tree / "Demo/project.json").write_text("{}", encoding="utf-8")
    _list_demo_files(tree)
    (tree / ".complete").write_text("key", encoding="utf-8")
    return tree


def test_a_whole_tree_is_used(tmp_path):
    tree = _stored(tmp_path)
    assert _demo_cache_is_whole(tree)
    assert (tree / ".complete").is_file()


def test_one_missing_file_costs_the_marker(tmp_path):
    tree = _stored(tmp_path)
    (tree / "Demo/runs/run1/Demo.icc").unlink()
    assert not _demo_cache_is_whole(tree)
    assert not (tree / ".complete").exists()      # so the new build may take its place


def test_a_tree_without_its_list_or_marker_is_not_used(tmp_path):
    tree = _stored(tmp_path)
    (tree / ".files").unlink()
    assert not _demo_cache_is_whole(tree)
    assert not _demo_cache_is_whole(tmp_path / "nothing here")
