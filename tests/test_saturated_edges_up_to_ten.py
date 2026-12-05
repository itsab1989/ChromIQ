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


class _S:
    def __init__(self):
        self.d = {}

    def get(self, k, default=None):
        return self.d.get(k, default)

    def set(self, k, v):
        self.d[k] = v


@pytest.fixture
def dlg():
    from PyQt6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from ui.dialogs.ti2_relayout_dialog import _AddPatchesDialog
    d = _AddPatchesDialog(_S())
    d._add_mode_gen.setChecked(True)
    d._refresh_add_mode()
    yield d
    d.deleteLater()


# The faces box's top per cube N, cube off counting as N = 2 (`_edges_cube_n`):
# the largest faces whose lattice stays wider than the de-dup distance 2.0,
# never below 4.3.93's 5, never above 10.
_FACES_MAX = {2: 10, 3: 10, 4: 10, 5: 10, 6: 8, 7: 7, 8: 6, 9: 5, 10: 5,
              11: 5, 12: 5, 20: 5, 30: 5}


def _set_cube(dlg, on, n=8):
    dlg._gen_cube_n.setValue(n)
    dlg._gen_cube.setChecked(on)
    dlg._update_gen_counts()


def test_the_window_offers_ten_and_keeps_its_defaults(dlg):
    assert G.EDGES_PER_GAP_MAX == 10
    assert dlg._GEN_FACTORY["sp"]["edges_n"] == 1
    assert dlg._GEN_FACTORY["sp"]["edges_faces"] == 0
    _set_cube(dlg, False)
    for w in (dlg._gen_edges_n, dlg._gen_edges_faces):
        assert (w.minimum(), w.maximum()) == (0, 10)
    # A saved state with values above the old cap loads as saved (cube off),
    # and an old one with 0-5 loads as it always did.
    for b, f in ((8, 10), (10, 6), (3, 5), (0, 0)):
        dlg._apply_gen_sets({"cb": {"edges": True},
                             "sp": {"edges_n": b, "edges_faces": f}})
        assert (dlg._gen_edges_n.value(), dlg._gen_edges_faces.value()) \
            == (b, f)
        assert dlg._collect_gen_sets()["sp"]["edges_n"] == b
        assert dlg._collect_gen_sets()["sp"]["edges_faces"] == f


@pytest.mark.parametrize("n,top", sorted(_FACES_MAX.items()))
def test_the_top_follows_the_cube(dlg, n, top):
    """Both boxes: the edge patches are spaced like the face lattice."""
    _set_cube(dlg, True, n)
    assert dlg._gen_edges_faces.maximum() == top
    assert dlg._gen_edges_n.maximum() == top
    _set_cube(dlg, False, n)
    assert dlg._gen_edges_faces.maximum() == 10
    assert dlg._gen_edges_n.maximum() == 10


def test_a_value_above_the_top_is_clamped_when_the_cube_changes(dlg):
    _set_cube(dlg, False)
    dlg._gen_edges.setChecked(True)
    dlg._gen_edges_faces.setValue(10)
    dlg._gen_edges_n.setValue(9)
    _set_cube(dlg, True, 8)
    assert dlg._gen_edges_faces.value() == 6
    assert dlg._gen_edges_n.value() == 6
    _set_cube(dlg, True, 12)
    assert dlg._gen_edges_faces.value() == 5
    assert dlg._gen_edges_n.value() == 5
    _set_cube(dlg, False)                     # the top opens; the value stays
    assert (dlg._gen_edges_faces.maximum(), dlg._gen_edges_faces.value()) \
        == (10, 5)
    assert (dlg._gen_edges_n.maximum(), dlg._gen_edges_n.value()) == (10, 5)


@pytest.mark.parametrize("window_cube_on", [True, False])
def test_a_saved_state_loads_clamped_to_its_own_cube(dlg, window_cube_on):
    """Clamped against the cube the STATE carries, not the one the window had
    before the load (the spins are set before the checkboxes)."""
    _set_cube(dlg, window_cube_on, 8)
    dlg._apply_gen_sets({"cb": {"edges": True, "cube": False},
                         "sp": {"cube_n": 8, "edges_n": 9, "edges_faces": 10}})
    assert (dlg._gen_edges_n.value(), dlg._gen_edges_faces.value()) == (9, 10)
    dlg._apply_gen_sets({"cb": {"edges": True, "cube": True},
                         "sp": {"cube_n": 8, "edges_n": 9, "edges_faces": 10}})
    assert (dlg._gen_edges_faces.maximum(), dlg._gen_edges_faces.value()) \
        == (6, 6)
    assert (dlg._gen_edges_n.maximum(), dlg._gen_edges_n.value()) == (6, 6)
    dlg._apply_gen_sets({"cb": {"edges": True, "cube": True},
                         "sp": {"cube_n": 12, "edges_n": 5, "edges_faces": 5}})
    assert (dlg._gen_edges_n.value(), dlg._gen_edges_faces.value()) \
        == (5, 5)                                      # 4.3.93's values kept


def test_the_cube_row_promises_what_ticking_it_adds(dlg):
    """With between 10 / faces 10 and the cube off, ticking the cube clamps
    both to 6; the cube row's struck number must already count with 6."""
    for n in dlg._GEN_CHECKS:
        getattr(dlg, f"_gen_{n}").setChecked(False)
    _set_cube(dlg, False, 8)
    dlg._gen_edges.setChecked(True)
    dlg._gen_edges_faces.setValue(10)
    dlg._gen_edges_n.setValue(10)
    dlg._update_gen_counts()
    before = len(dlg._build_generated_program())
    promised = int(dlg._gen_cube_count.text().split()[0])
    _set_cube(dlg, True, 8)
    assert len(dlg._build_generated_program()) == before + promised


@pytest.mark.parametrize("which", ["both", "between", "faces"])
@pytest.mark.parametrize("n", range(2, 10))
def test_at_the_top_nothing_is_moved_and_it_is_quick(n, which):
    """At each N whose top is above 4.3.93's 5 or equal to it by the rule
    (N = 2..9), "Ensure unique colours" moves no patch (they stay on the
    faces) and takes well under 2 s. N >= 10 keeps 4.3.93's 5, unchanged."""
    import time
    top = _FACES_MAX[n]
    b, f = {"both": (top, top), "between": (top, 1), "faces": (1, top)}[which]
    prog = _program(True, n, b, f)
    t = time.perf_counter()
    out = G.enforce_min_distance(prog, 2.0)
    assert time.perf_counter() - t < 2.0
    assert out == [tuple(float(c) for c in p) for p in prog]
