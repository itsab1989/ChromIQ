"""Saturated edges 'between' and 'faces' go up to 10 (4.3.94).

Nelson asked for more than 5 on the forum (post 150616) and Basti approved 10.
The cap of 5 came from 3.11.9 and lived only in the two spin boxes; the
generators always took any value. So the proof has two halves:

* every value the old window could set (0-5) builds exactly the patches it
  built before, checked against digests made from origin/master's
  ``workflow/patch_generators.py`` (112e64671) and kept in
  ``tests/data/saturated_edges_0_to_5_digests.json``;
* the new values (8 and 10) build sound patches: inside 0..100, no repeats,
  on the cube's edges and faces, and as many as the row's count promises.
"""
import hashlib
import json
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from workflow import patch_generators as G  # noqa: E402

_DIGESTS = os.path.join(os.path.dirname(__file__), "data",
                        "saturated_edges_0_to_5_digests.json")


def _digest(pts):
    return hashlib.sha256(repr([tuple(round(c, 9) for c in p) for p in pts])
                          .encode()).hexdigest()[:16]


def _program(cube_on, cube_n, between, faces):
    """What the window builds for the row, in the window's order: the cube
    (when on), then the edges (with the 8 tips when the cube is off), then the
    faces, all keyed to the cube's N or 2 (``_edges_cube_n``)."""
    cn = cube_n if cube_on else 2
    return ((G.rgb_cube(cube_n) if cube_on else [])
            + G.gamut_edges_between(cn, between, not cube_on)
            + G.gamut_faces_between(cn, faces))


with open(_DIGESTS, encoding="utf-8") as _f:
    _OLD = json.load(_f)

_KEYS = sorted(k for k in _OLD if not k.startswith("dedup-"))


def test_the_digest_table_covers_every_old_value():
    """0-5 on both boxes, cube off and cube on at six sizes."""
    assert len(_KEYS) == 7 * 36
    assert len([k for k in _OLD if k.startswith("dedup-")]) == 3 * 36


@pytest.mark.parametrize("key", _KEYS)
def test_values_0_to_5_build_what_they_built_before(key):
    cube, n, b, f = key.split("-")
    prog = _program(cube == "on", int(n), int(b), int(f))
    count, digest = _OLD[key]
    assert len(prog) == count
    assert _digest(prog) == digest, f"{key}: the patches changed"


@pytest.mark.parametrize("key", sorted(k for k in _OLD if k.startswith("dedup-")))
def test_values_0_to_5_are_spaced_as_before(key):
    """'Ensure unique colours' nudges later patches clear; same result."""
    _d, cube, n, b, f = key.split("-")
    prog = _program(cube == "on", int(n), int(b), int(f))
    assert _digest(G.enforce_min_distance(prog, 2.0)) == _OLD[key]


def _on_an_edge(p):
    return sum(1 for c in p if c in (0.0, 100.0)) >= 2


def _on_a_face(p):
    return any(c in (0.0, 100.0) for c in p)


@pytest.mark.parametrize("per_gap", [8, 10])
@pytest.mark.parametrize("cube_on,cube_n", [(False, 8), (True, 2), (True, 4),
                                            (True, 8)])
def test_eight_and_ten_build_sound_edges_and_faces(cube_on, cube_n, per_gap):
    cn = cube_n if cube_on else 2
    edges = G.gamut_edges_between(cn, per_gap, not cube_on)
    faces = G.gamut_faces_between(cn, per_gap)
    assert len(edges) == G.gamut_edges_between_count(cn, per_gap, not cube_on)
    assert len(faces) == G.gamut_faces_between_count(cn, per_gap)
    for p in edges + faces:
        assert all(0.0 <= c <= 100.0 for c in p), p
    assert all(_on_an_edge(p) for p in edges)
    assert all(_on_a_face(p) for p in faces)
    # Faces stay off the perimeter, which is the edges' share.
    assert not any(_on_an_edge(p) for p in faces)
    whole = _program(cube_on, cube_n, per_gap, per_gap)
    rounded = [tuple(round(c, 6) for c in p) for p in whole]
    assert len(set(rounded)) == len(rounded), "a patch is repeated"


def test_the_window_offers_ten_and_keeps_its_defaults():
    from PyQt6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from ui.dialogs.ti2_relayout_dialog import _AddPatchesDialog

    class _S:
        def __init__(self):
            self.d = {}

        def get(self, k, default=None):
            return self.d.get(k, default)

        def set(self, k, v):
            self.d[k] = v

    dlg = _AddPatchesDialog(_S())
    try:
        assert G.EDGES_PER_GAP_MAX == 10
        for w in (dlg._gen_edges_n, dlg._gen_edges_faces):
            assert (w.minimum(), w.maximum()) == (0, 10)
        assert dlg._GEN_FACTORY["sp"]["edges_n"] == 1
        assert dlg._GEN_FACTORY["sp"]["edges_faces"] == 0
        # A saved state from 4.3.94 with values above the old cap loads as
        # saved, and an old one with 0-5 loads as it always did.
        for b, f in ((8, 10), (10, 6), (3, 5), (0, 0)):
            dlg._apply_gen_sets({"cb": {"edges": True},
                                 "sp": {"edges_n": b, "edges_faces": f}})
            assert (dlg._gen_edges_n.value(), dlg._gen_edges_faces.value()) \
                == (b, f)
            assert dlg._collect_gen_sets()["sp"]["edges_n"] == b
            assert dlg._collect_gen_sets()["sp"]["edges_faces"] == f
    finally:
        dlg.deleteLater()
