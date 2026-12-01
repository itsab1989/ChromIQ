"""Change Order: the order a project's runs are LISTED in (Knut, 2026-11-30).

The order is display only. ``project.json`` gets ``run_order``, a list of
``{"id", "uid"}`` (the uid lives in the run's own ``meta.json`` and moves with
the folder); folders, run numbers, ``runs[]`` and everything inside the runs
are never touched. A project nobody reordered writes exactly the file it
always wrote and looks exactly as it always did.

The rules proved here:

* reconcile: junk, stale ids, a run whose uid is not the one stored all drop
  the WHOLE order (challenge F1: an older ChromIQ's Delete renumbers, so the
  entries that still "fit" by id name other runs); runs not named are
  appended in number order;
* the F1 scenarios: a partial order plus an old-style delete, and a delete
  followed by a create that takes the freed number;
* set_run_order, create, duplicate, delete (the order follows the
  renumbering, lands on the last run in the list), older builds;
* the bar: labels only for a reordered project, the Change Order line under
  the open list (Knut and Basti, 2026-12-01: no button on the bar), which no
  key, wheel or type-ahead can reach and which follows the tab's accent; the
  window, Cancel writes nothing, Apply writes once and is not a target
  change;
* F9: after a reorder, every row of the list selects that run's own folder.
"""
from __future__ import annotations

import json
from dataclasses import fields
from pathlib import Path

import pytest

import core.run_delete as rd
from core.file_manager import (Project, ProjectManifest, RunMeta,
                               peek_project, reconcile_run_order)

DESCS = {"run1": "Canson Rag, first try", "run2": "Epson Matte",
         "run3": "Canson Rag, 2 drops less", "run4": "Hahnemühle PhotoRag",
         "run5": "Baryta gloss", "run6": "Baryta matte"}


class _Target:
    def __init__(self, profile_run):
        self.profile_run = profile_run
        self.run_type = "profiling"
        self.verification_id = ""

    def is_verification(self):
        return False

    def is_calibration(self):
        return False


def _project(base: Path, n: int = 4, name: str = "Order-P") -> Project:
    p = Project.create(base / name, name)
    p.current_run().ensure_dir()
    for _ in range(n - 1):
        p.new_run()
    for r in p.all_runs():
        meta = r.load_meta()
        meta.description = DESCS.get(r.id, r.id)
        r.save_meta(meta)
    return Project.load(p.root)


def _raw(p: Project) -> dict:
    return json.loads(p.manifest_path.read_text(encoding="utf-8"))


def _descs_in_list_order(p: Project) -> list:
    return [p.run(r).load_meta().description for r in p.ordered_run_ids()]


# ---------------------------------------------------------------------------
# reconcile, the pure rule
# ---------------------------------------------------------------------------
RUNS = ["run1", "run2", "run3", "run4"]
UIDS = {"run1": "a", "run2": "b", "run3": "c", "run4": "d"}


def _e(*ids):
    return [{"id": i, "uid": UIDS[i]} for i in ids]


@pytest.mark.parametrize("stored", [None, [], {}, ""])
def test_no_stored_order_is_number_order_and_no_reset(stored):
    assert reconcile_run_order(RUNS, stored, UIDS.get) == (RUNS, False)


@pytest.mark.parametrize("stored", [
    "run1", {"id": "run1"}, [1, 2], [{"id": "run1"}],
    [{"id": "", "uid": "a"}], [{"id": "../x", "uid": "a"}],
    [{"id": "run1", "uid": "a"}, {"id": "run1", "uid": "a"}],
    [{"id": "run9", "uid": "z"}],
    [{"id": "run2", "uid": "WRONG"}],
])
def test_any_entry_that_does_not_fit_drops_the_whole_order(stored):
    assert reconcile_run_order(RUNS, stored, UIDS.get) == (RUNS, True)


def test_named_runs_first_then_the_rest_in_number_order():
    ids, reset = reconcile_run_order(RUNS, _e("run4", "run2"), UIDS.get)
    assert not reset
    assert ids == ["run4", "run2", "run1", "run3"]
    assert sorted(ids) == sorted(RUNS)


def test_an_unreadable_run_does_not_fit():
    def boom(_rid):
        raise OSError("no")
    assert reconcile_run_order(RUNS, _e("run2"), boom) == (RUNS, True)


def test_run10_is_not_sorted_as_text(tmp_path):
    p = _project(tmp_path, n=11)
    assert p.ordered_run_ids()[-2:] == ["run10", "run11"]
    p.set_run_order(["run11"] + [f"run{i}" for i in range(1, 11)])
    p = Project.load(p.root)
    assert p.ordered_run_ids()[:3] == ["run11", "run1", "run2"]
    assert p.run_positions()["run10"] == 11


# ---------------------------------------------------------------------------
# set_run_order
# ---------------------------------------------------------------------------
def test_never_reordered_writes_no_key_and_has_no_positions(tmp_path):
    p = _project(tmp_path)
    assert "run_order" not in _raw(p)
    assert p.run_positions() == {}
    assert p.ordered_run_ids() == RUNS


def test_new_runs_get_a_uid_and_fresh_does_not(tmp_path):
    p = _project(tmp_path, n=3)
    uids = [p.run(r).load_meta().uid for r in ("run2", "run3")]
    assert all(uids) and len(set(uids)) == 2
    # `fresh` also stands in for an unreadable meta.json: never random.
    assert RunMeta.fresh("run9").uid == ""


def test_apply_writes_the_order_and_nothing_else(tmp_path):
    p = _project(tmp_path)
    before_runs = _raw(p)["runs"]
    folders = sorted(x.name for x in p.runs_root.iterdir())
    p.set_run_order(["run1", "run3", "run4", "run2"])
    raw = _raw(p)
    assert raw["runs"] == before_runs
    assert [e["id"] for e in raw["run_order"]] == ["run1", "run3", "run4",
                                                   "run2"]
    assert all(e["uid"] for e in raw["run_order"])
    assert sorted(x.name for x in p.runs_root.iterdir()) == folders
    again = Project.load(p.root)
    assert again.ordered_run_ids() == ["run1", "run3", "run4", "run2"]
    assert again.run_positions() == {"run1": 1, "run3": 2, "run4": 3,
                                     "run2": 4}
    assert [r.id for r in again.all_runs()] == RUNS     # number order kept


def test_number_order_removes_the_key(tmp_path):
    p = _project(tmp_path)
    p.set_run_order(["run2", "run1", "run3", "run4"])
    assert "run_order" in _raw(p)
    p.set_run_order(list(RUNS))
    assert "run_order" not in _raw(p)
    assert p.run_positions() == {}


@pytest.mark.parametrize("bad", [["run1", "run2"], ["run1", "run1", "run2",
                                  "run3"], RUNS + ["run9"]])
def test_a_wrong_set_is_refused_and_nothing_written(tmp_path, bad):
    p = _project(tmp_path)
    before = p.manifest_path.read_bytes()
    with pytest.raises(ValueError):
        p.set_run_order(bad)
    assert p.manifest_path.read_bytes() == before


def test_a_write_failure_puts_the_old_order_back(tmp_path, monkeypatch):
    p = _project(tmp_path)
    p.set_run_order(["run2", "run1", "run3", "run4"])
    stored = p._manifest.run_order

    def fail():
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(p, "save_manifest", fail)
    with pytest.raises(OSError):
        p.set_run_order(["run4", "run3", "run2", "run1"])
    assert p._manifest.run_order == stored


def test_old_runs_get_their_uid_at_the_first_apply(tmp_path):
    p = _project(tmp_path)
    run1 = p.run("run1")
    meta = run1.load_meta()
    meta.uid = ""                       # a run made before this version
    run1.save_meta(meta)
    # an older ChromIQ's duplicate copied run2's uid into run3
    m3 = p.run("run3").load_meta()
    m3.uid = p.run("run2").load_meta().uid
    p.run("run3").save_meta(m3)
    p.set_run_order(["run3", "run2", "run1", "run4"])
    uids = [p.run(r).load_meta().uid for r in RUNS]
    assert all(uids) and len(set(uids)) == 4
    assert Project.load(p.root).ordered_run_ids() == ["run3", "run2",
                                                      "run1", "run4"]


def test_uid_is_never_carried_into_a_duplicate():
    from core.file_manager import DUPLICATE_META_FRESH
    assert "uid" in DUPLICATE_META_FRESH


# ---------------------------------------------------------------------------
# creating runs: new ones go last, the key is untouched
# ---------------------------------------------------------------------------
def _with_chart(run):
    stem = run.stem
    for ext in (".ti1", ".ti2", ".channels.json"):
        (run.dir / f"{stem}{ext}").write_text("x", encoding="utf-8")


def test_new_runs_land_last_and_the_key_is_unchanged(tmp_path):
    from core.measurement_target import MeasurementTarget, resolve_run
    p = _project(tmp_path)
    p.set_run_order(["run4", "run1", "run3", "run2"])
    key = _raw(p)["run_order"]
    p.new_run()                                          # run5
    t = MeasurementTarget()
    t.profile_run = ""
    resolve_run(p, t, create=True)                       # run6
    src = p.run("run1")
    _with_chart(src)
    p.duplicate_run(src)                                 # run7
    assert p.ordered_run_ids() == ["run4", "run1", "run3", "run2", "run5",
                                   "run6", "run7"]
    assert _raw(p)["run_order"] == key
    assert p.run("run7").load_meta().uid not in {
        p.run(r).load_meta().uid for r in ("run1", "run2", "run3", "run4")}


def test_a_never_reordered_project_never_gets_the_key(tmp_path):
    p = _project(tmp_path)
    p.new_run()
    src = p.run("run2")
    _with_chart(src)
    p.duplicate_run(src)
    rd.delete_run(p, rd.plan_for(p, _Target("run3")))
    assert "run_order" not in _raw(Project.load(p.root))


# ---------------------------------------------------------------------------
# delete: the order follows the renumbering, in the same save
# ---------------------------------------------------------------------------
def test_delete_keeps_every_description_at_its_place(tmp_path):
    p = _project(tmp_path, n=6)
    order = ["run5", "run1", "run4", "run2", "run6", "run3"]
    p.set_run_order(order)
    before = _descs_in_list_order(p)
    plan = rd.plan_for(p, _Target("run2"))
    assert plan.custom_order
    # the last in the LIST is run3, which stays run3 after the delete of run2
    # renumbers run3 -> run2
    assert plan.lands_on == "run2"
    current = rd.delete_run(p, plan)
    again = Project.load(p.root)
    expected = [d for d in before if d != DESCS["run2"]]
    assert _descs_in_list_order(again) == expected
    assert current == "run2"
    assert again._manifest.current_run == "run2"
    assert again.run("run2").load_meta().description == DESCS["run3"]


def test_delete_window_says_last_in_your_list(tmp_path):
    p = _project(tmp_path)
    p.set_run_order(["run4", "run1", "run3", "run2"])
    plan = rd.plan_for(p, _Target("run1"))
    # last in the list is run2, which becomes run1 once run1 is gone
    assert plan.lands_on == "run1"
    assert "the last run in your list, run 1" in rd.message_for(plan)


def test_delete_without_custom_order_is_as_before(tmp_path):
    p = _project(tmp_path, n=5)
    plan = rd.plan_for(p, _Target("run2"))
    assert not plan.custom_order
    assert plan.lands_on == "run4"
    assert "last run in the project" in rd.message_for(plan)
    assert rd.delete_run(p, plan) == "run4"


def test_delete_that_restores_number_order_drops_the_key(tmp_path):
    p = _project(tmp_path, n=3)
    p.set_run_order(["run1", "run3", "run2"])
    rd.delete_run(p, rd.plan_for(p, _Target("run3")))
    raw = _raw(Project.load(p.root))
    assert "run_order" not in raw
    assert raw["runs"] == ["run1", "run2"]


STEPS = [("journal_written", 0), ("trashed", 0), ("phase1", 0),
         ("phase2", 0), ("metas_written", 0), ("reports_written", 0),
         ("manifest_written", 0)]


class _Crash(BaseException):
    pass


@pytest.mark.parametrize("step", STEPS, ids=[f"{n}-{i}" for n, i in STEPS])
def test_a_crash_never_lists_a_run_twice_or_writes_on_open(tmp_path,
                                                         monkeypatch, step):
    p = _project(tmp_path, n=5)
    p.set_run_order(["run5", "run1", "run4", "run2", "run3"])

    def point(name, i=0):
        if (name, i) == step:
            raise _Crash(step)
    monkeypatch.setattr(rd, "_crash_point", point)
    with pytest.raises(_Crash):
        rd.delete_run(p, rd.plan_for(p, _Target("run2")))
    monkeypatch.setattr(rd, "_crash_point", lambda *a, **k: None)
    again = Project.load(p.root)
    before = again.manifest_path.read_bytes()
    ids = again.ordered_run_ids()
    assert sorted(ids) == sorted(again._manifest.runs)
    assert len(set(ids)) == len(ids)
    # an unfinished delete: the bar's "forget" writes nothing
    if again.unfinished_delete is not None:
        assert again.forget_stale_run_order() is False
        assert again.manifest_path.read_bytes() == before


# ---------------------------------------------------------------------------
# F1: an OLDER ChromIQ changes the runs under a stored order
# ---------------------------------------------------------------------------
def _old_build_delete(p: Project, run_id: str) -> None:
    """What 4.3.81's Delete does: trash the run, rename the ones after it
    down by one, rewrite runs[] in number order. It carries run_order as an
    unknown key and never looks at it."""
    import shutil
    ids = [r.id for r in p.all_runs()]
    shutil.rmtree(p.run(run_id).dir)
    survivors = [r for r in ids if r != run_id]
    for i, old in enumerate(survivors, start=1):
        if old != f"run{i}":
            (p.runs_root / old).rename(p.runs_root / f"run{i}")
            m = p.run(f"run{i}").load_meta()
            m.run_id = f"run{i}"
            p.run(f"run{i}").save_meta(m)
    raw = _raw(p)
    raw["runs"] = [f"run{i}" for i in range(1, len(survivors) + 1)]
    raw["current_run"] = raw["runs"][-1]
    p.manifest_path.write_text(json.dumps(raw), encoding="utf-8")


def _old_build_new_run(p: Project) -> None:
    """4.3.81's new_run: a folder, a meta WITHOUT a uid, appended."""
    raw = _raw(p)
    rid = f"run{len(raw['runs']) + 1}"
    (p.runs_root / rid).mkdir()
    (p.runs_root / rid / "meta.json").write_text(json.dumps(
        {"run_id": rid, "description": "made by the old build"}),
        encoding="utf-8")
    raw["runs"].append(rid)
    p.manifest_path.write_text(json.dumps(raw), encoding="utf-8")


def test_f1_partial_order_then_an_old_build_deletes(tmp_path):
    p = _project(tmp_path, n=4)
    p.set_run_order(["run1", "run4", "run2", "run3"])
    p.new_run()
    p.new_run()                         # run5, run6: not in the key
    _old_build_delete(p, "run2")        # every key id still exists
    again = Project.load(p.root)
    ids, reset = again.run_order_state()
    assert reset
    assert ids == ["run1", "run2", "run3", "run4", "run5"]
    assert again.run_positions() == {}
    assert again.forget_stale_run_order() is True
    assert "run_order" not in _raw(again)
    assert again.forget_stale_run_order() is False      # told once


def test_f1_delete_then_create_takes_the_freed_number(tmp_path):
    p = _project(tmp_path, n=4)
    p.set_run_order(["run1", "run4", "run2", "run3"])
    _old_build_delete(p, "run2")        # run4 is gone ...
    _old_build_new_run(p)               # ... and a brand-new run4 appears
    again = Project.load(p.root)
    assert set(again._manifest.runs) == {"run1", "run2", "run3", "run4"}
    ids, reset = again.run_order_state()
    assert reset and ids == ["run1", "run2", "run3", "run4"]
    # the picker follows the same rule
    peek = peek_project(again.root)
    assert peek.run_positions == ()
    assert [r.id for r in peek.runs] == ["run1", "run2", "run3", "run4"]


def test_runs_an_old_build_adds_are_listed_last(tmp_path):
    p = _project(tmp_path, n=3)
    p.set_run_order(["run3", "run1", "run2"])
    _old_build_new_run(p)
    again = Project.load(p.root)
    assert again.run_order_state() == (["run3", "run1", "run2", "run4"],
                                       False)


def test_an_older_4_3_build_carries_the_key(tmp_path):
    p = _project(tmp_path)
    p.set_run_order(["run2", "run1", "run3", "run4"])
    raw = _raw(p)

    # a 4.3.x ProjectManifest without the field: carried as unknown
    from dataclasses import make_dataclass
    from core.file_manager import meta_to_json, split_known_fields
    old_fields = [(f.name, f.type, f) for f in fields(ProjectManifest)
                  if f.name != "run_order"]
    Old = make_dataclass("Old", old_fields)
    mine, rest = split_known_fields(Old, raw)
    assert "run_order" in rest
    out = meta_to_json(Old(**mine, unknown_fields=rest))
    assert out["run_order"] == raw["run_order"]

    # a 4.2-style filter loads without error and simply loses it
    known = {f.name for f in fields(ProjectManifest)} - {"run_order",
                                                         "unknown_fields"}
    ProjectManifest(**{k: v for k, v in raw.items() if k in known})


def test_peek_lists_the_order_and_strays_last_without_a_place(tmp_path):
    p = _project(tmp_path)
    p.set_run_order(["run3", "run1", "run4", "run2"])
    (p.runs_root / "run7").mkdir()                     # a stray folder
    peek = peek_project(p.root)
    assert [r.id for r in peek.runs] == ["run3", "run1", "run4", "run2",
                                         "run7"]
    assert dict(peek.run_positions) == {"run3": 1, "run1": 2, "run4": 3,
                                        "run2": 4}
    assert peek.run_id == p._manifest.current_run       # not "#1"


def test_peek_and_bar_agree_with_a_missing_run_folder(tmp_path):
    import shutil
    p = _project(tmp_path)
    p.set_run_order(["run3", "run1", "run4", "run2"])
    shutil.rmtree(p.run("run1").dir)                   # lost by hand
    again = Project.load(p.root)
    # run1 has no meta any more, so its uid no longer matches: number order
    # in both lists, never two different "#" for one run
    assert again.run_positions() == dict(peek_project(p.root).run_positions)


# ---------------------------------------------------------------------------
# The bar and the window
# ---------------------------------------------------------------------------
class _FM:
    def __init__(self, root):
        self._root = root
        self._p = None

    def working_dir(self):
        return self._root

    def project(self):
        if self._p is None:
            self._p = Project.load(self._root)
        return self._p


@pytest.fixture
def bar(qapp, tmp_path):
    from ui.measurement_target_bar import (MeasurementTargetBar,
                                           MeasurementTargetController)
    p = _project(tmp_path, n=5)
    ctl = MeasurementTargetController(_FM(p.root))
    b = MeasurementTargetBar(ctl)
    b.resize(1000, 60)
    b.show()
    qapp.processEvents()
    yield b, ctl, p
    b.hide()
    b.deleteLater()


def _texts(c):
    return [c.itemText(i) for i in range(c.count())]


def _note(b):
    return b._run_combo._order_note


def _link_point(note):
    """A point on the note's "click here", found the way a pointer would."""
    from PyQt6.QtCore import QPoint
    r = note.rect()
    for y in range(r.top(), r.bottom(), 2):
        for x in range(r.left(), r.right(), 2):
            if note._on_link(QPoint(x, y)):
                return QPoint(x, y)
    raise AssertionError("no link in the note")


def _click_link(b, qapp):
    """Open the Profile run list and click "click here" in its last line."""
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest
    c = b._run_combo
    c.showPopup()
    qapp.processEvents()
    note = _note(b)
    assert note.isVisible(), "the Change Order line is not in the open list"
    QTest.mouseClick(note, Qt.MouseButton.LeftButton,
                     Qt.KeyboardModifier.NoModifier, _link_point(note))
    qapp.processEvents()


def test_a_never_reordered_bar_looks_as_today(bar):
    b, ctl, p = bar
    assert _texts(b._run_combo) == [f"Run {i} (overwrite)"
                                    for i in range(1, 6)] + ["New run"]
    assert b._run_combo.order_link_shown()
    assert _note(b).link() == "click here"
    assert _note(b).text().endswith("click here.")


def test_there_is_no_change_order_button_on_the_bar(bar):
    """Knut and Basti, 2026-12-01: the line under the list replaces the
    button; Duplicate and Delete keep their places, with nothing between."""
    b, ctl, p = bar
    assert not hasattr(b, "_order_btn")
    import ui.bar_icons as bi
    assert not hasattr(bi, "change_order_button")
    assert not hasattr(bi, "draw_change_order")
    row = b._run_combo.parentWidget().layout().itemAt(0).layout()
    widgets = [row.itemAt(i).widget() for i in range(row.count())]
    widgets = [w for w in widgets if w is not None]
    assert widgets.index(b._duplicate_tip) + 1 == widgets.index(b._delete_btn)
    assert widgets.index(b._run_combo) + 1 == widgets.index(b._type_label)


def test_the_line_is_not_there_with_one_run(qapp, tmp_path):
    from ui.measurement_target_bar import (MeasurementTargetBar,
                                           MeasurementTargetController)
    p = _project(tmp_path, n=1, name="One")
    ctl = MeasurementTargetController(_FM(p.root))
    b = MeasurementTargetBar(ctl)
    assert not b._run_combo.order_link_shown()
    b.deleteLater()


def test_the_line_is_not_there_while_locked(bar):
    b, ctl, p = bar
    assert b._run_combo.order_link_shown()
    b.set_locked(True)
    b.refresh()
    assert not b._run_combo.order_link_shown()
    b.set_locked(False)
    b.refresh()
    assert b._run_combo.order_link_shown()


def test_no_key_wheel_or_type_ahead_reaches_the_line(bar, monkeypatch, qapp):
    """Challenge F2 and F3 were about a list ENTRY: the arrow keys, End, the
    wheel and typed letters of a box can land on an entry. The line is not
    one, so whatever they do, they choose a run or "New run" and never open
    Change Order."""
    from PyQt6.QtCore import QPoint, QPointF, Qt
    from PyQt6.QtGui import QWheelEvent
    from PyQt6.QtTest import QTest
    from ui.dialogs.run_order_dialog import RunOrderDialog
    opened = []
    monkeypatch.setattr(RunOrderDialog, "exec",
                        lambda dlg: opened.append(1) or 0)
    b, ctl, p = bar
    c = b._run_combo
    allowed = {f"run{i}" for i in range(1, 6)} | {c.itemData(c.count() - 1)}
    assert c.count() == 6                     # five runs and "New run"

    def check():
        qapp.processEvents()
        assert c.currentData() in allowed
        assert opened == []

    # the closed box
    for key in (Qt.Key.Key_End, Qt.Key.Key_Down, Qt.Key.Key_Down,
                Qt.Key.Key_PageDown, Qt.Key.Key_Home, Qt.Key.Key_Up):
        QTest.keyClick(c, key)
        check()
    for ch in "cnrt#":
        QTest.keyClicks(c, ch)
        check()
    for delta in (-120, -120, -120, -120, -120, -120, -120, 120):
        ev = QWheelEvent(QPointF(5, 5), QPointF(c.mapToGlobal(QPoint(5, 5))),
                         QPoint(0, 0), QPoint(0, delta),
                         Qt.MouseButton.NoButton,
                         Qt.KeyboardModifier.NoModifier,
                         Qt.ScrollPhase.NoScrollPhase, False)
        qapp.sendEvent(c, ev)
        check()
    # the open list: the keys move through the rows, and End lands on the
    # last ROW, "New run", never below it
    c.showPopup()
    qapp.processEvents()
    view = c.view()
    QTest.keyClick(view, Qt.Key.Key_End)
    qapp.processEvents()
    assert view.currentIndex().row() == c.count() - 1
    for _ in range(4):
        QTest.keyClick(view, Qt.Key.Key_Down)
        QTest.keyClick(view, Qt.Key.Key_PageDown)
    qapp.processEvents()
    assert view.currentIndex().row() == c.count() - 1
    for ch in "click":
        view.keyboardSearch(ch)
        qapp.processEvents()
        assert 0 <= view.currentIndex().row() < c.count()
    note = _note(b)
    ev = QWheelEvent(QPointF(5, 5), QPointF(note.mapToGlobal(QPoint(5, 5))),
                     QPoint(0, 0), QPoint(0, -120), Qt.MouseButton.NoButton,
                     Qt.KeyboardModifier.NoModifier,
                     Qt.ScrollPhase.NoScrollPhase, False)
    qapp.sendEvent(note, ev)
    QTest.keyClick(view, Qt.Key.Key_Return)
    check()
    assert c.currentData() == c.itemData(c.count() - 1)     # "New run"
    # a click on the line's words (not the link) chooses nothing either
    c.showPopup()
    qapp.processEvents()
    QTest.mouseClick(note, Qt.MouseButton.LeftButton,
                     Qt.KeyboardModifier.NoModifier, QPoint(note.width() // 2,
                                                            3))
    check()
    c.hidePopup()


def test_the_open_list_fits_its_rows_and_the_line(bar, qapp):
    """The frame grows by the line and no more: no empty band under the
    rows, no row hidden behind the line, and the list wide enough that the
    line reads in a few lines rather than a column of words."""
    b, ctl, p = bar
    c = b._run_combo
    c.showPopup()
    qapp.processEvents()
    try:
        view = c.view()
        rows = sum(view.sizeHintForRow(r) for r in range(c.count()))
        assert abs(view.viewport().height() - rows) <= 4, \
            (view.viewport().height(), rows)
        note = _note(b)
        assert note.isVisible()
        assert note.geometry().top() >= view.geometry().bottom()
        line_h = note.fontMetrics().lineSpacing()
        text_h = note.height() - 2 * (note.PAD + note.INSET)
        assert text_h <= 3 * line_h + 2, "the line wraps into a narrow column"
    finally:
        c.hidePopup()


def test_on_a_short_screen_the_line_stays_on_it(qapp, tmp_path, monkeypatch):
    """A long run list on a screen shorter than the list and the line (a
    1366 x 768 screen at 150 % is about 480 points high): the rows give way
    and scroll, the frame is never taller than the screen, and the Change
    Order line stays whole at the bottom of it."""
    from PyQt6.QtCore import QRect
    from ui.measurement_target_bar import (MeasurementTargetBar,
                                           MeasurementTargetController)
    p = _project(tmp_path, n=30, name="Long")
    ctl = MeasurementTargetController(_FM(p.root))
    b = MeasurementTargetBar(ctl)
    b.resize(1000, 60)
    b.show()
    qapp.processEvents()
    c = b._run_combo
    real = c.screen()
    short = QRect(real.availableGeometry().topLeft(),
                  real.availableGeometry().size())
    short.setHeight(300)

    class _Short:
        def availableGeometry(self):
            return QRect(short)

    monkeypatch.setattr(c, "screen", lambda: _Short())
    try:
        c.showPopup()
        qapp.processEvents()
        view = c.view()
        frame = view.window()
        note = _note(b)
        assert note.isVisible()
        assert frame.height() <= short.height(), frame.geometry()
        # The frame's place is not compared: the offscreen platform shifts a
        # window by its own 2 px margin after it is placed. Its height and
        # the note whole inside it are what keep the line on the screen.
        assert note.geometry().bottom() <= frame.height() - 1, \
            (note.geometry(), frame.geometry())
        assert view.viewport().height() >= view.sizeHintForRow(0)
    finally:
        c.hidePopup()
        b.hide()
        b.deleteLater()


def test_the_line_follows_the_tab_accent(bar):
    from ui.styles import TAB_COLORS
    from ui.theme import accent_note_colours
    b, ctl, p = bar
    seen = []
    for colour in TAB_COLORS:
        b.set_accent(colour)
        got = _note(b).colours()
        assert got == accent_note_colours(colour)
        seen.append(got["border"])
    assert len(set(seen)) == len(TAB_COLORS)


def test_switching_tabs_recolours_the_line(qapp, tmp_path):
    """The bar is shared by the five tabs: switching tab, with the list
    closed, gives the line that tab's accent (Basti, 2026-12-01)."""
    from core.settings import AppSettings
    from ui.main_window import MainWindow
    from ui.measurement_target_bar import MeasurementTargetBar
    from ui.styles import TAB_COLORS
    from ui.theme import accent_note_colours
    s = AppSettings()
    s.set("custom_output_path", str(tmp_path / "out"))
    s.set("session_project", "")
    s.set("restore_last_session", False)
    w = MainWindow(s)
    w.show()
    qapp.processEvents()
    try:
        bar_ = w.findChild(MeasurementTargetBar)
        note = bar_._run_combo._order_note
        got = []
        for i in (0, 2, 3, 1):
            w._tabs.setCurrentIndex(i)
            qapp.processEvents()
            assert note.colours() == accent_note_colours(TAB_COLORS[i])
            got.append(note.colours()["border"])
        assert len(set(got)) == 4
    finally:
        w.close()


def _run_dialog(monkeypatch, steps, accept):
    """Patch exec so the window's buttons are pressed as a person would."""
    from ui.dialogs.run_order_dialog import RunOrderDialog
    seen = {}

    def fake_exec(dlg):
        seen["dlg"] = dlg
        seen["start"] = dlg.result_ids()
        seen["selected"] = dlg._list.currentItem().data(0x0100)
        for s in steps:
            s(dlg)
        seen["labels"] = [dlg._list.item(i).text()
                          for i in range(dlg._list.count())]
        seen["apply_enabled"] = dlg._apply.isEnabled()
        return (dlg.DialogCode.Accepted if accept
                else dlg.DialogCode.Rejected)
    monkeypatch.setattr(RunOrderDialog, "exec", fake_exec)
    return seen


def _select(row):
    def f(dlg):
        dlg._list.setCurrentRow(row)
    return f


def _up(dlg):
    dlg._up.click()


def _down(dlg):
    dlg._down.click()


def test_cancel_writes_nothing(bar, monkeypatch, qapp):
    b, ctl, p = bar
    ctl.set_profile_run("run2")
    before = p.manifest_path.read_bytes()
    seen = _run_dialog(monkeypatch, [_select(4), _up, _up, _up], accept=False)
    _click_link(b, qapp)
    assert not b._run_combo.view().isVisible()      # the list closed first
    assert seen["selected"] == "run2"       # opened on the bar's run
    assert seen["labels"][1] == "#2 (run 5)"
    assert p.manifest_path.read_bytes() == before
    assert _texts(b._run_combo)[0] == "Run 1 (overwrite)"


def test_the_window_opens_after_the_click_not_inside_it(bar, monkeypatch,
                                                         qapp):
    """Change Order's modal window opens from the event loop once the list
    has closed, never inside the click's own delivery to the popup (as the
    preset note's link does: a nested exec() in a popup child's
    mouseReleaseEvent is the crash class CLAUDE.md names)."""
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest
    from ui.dialogs.run_order_dialog import RunOrderDialog
    opened = []
    monkeypatch.setattr(RunOrderDialog, "exec",
                        lambda dlg: opened.append(1) or 0)
    b, ctl, p = bar
    c = b._run_combo
    c.showPopup()
    qapp.processEvents()
    note = _note(b)
    QTest.mouseClick(note, Qt.MouseButton.LeftButton,
                     Qt.KeyboardModifier.NoModifier, _link_point(note))
    assert opened == [], "the window opened inside the click's delivery"
    assert not c.view().isVisible()                 # the list closed first
    qapp.processEvents()
    assert opened == [1]


def test_apply_reorders_the_list_and_is_not_a_target_change(bar, monkeypatch,
                                                             qapp):
    b, ctl, p = bar
    ctl.set_profile_run("run3")
    changed = []
    ctl.changed.connect(lambda: changed.append(1))
    seen = _run_dialog(monkeypatch, [_select(4), _up, _up, _up, _up],
                       accept=True)
    _click_link(b, qapp)
    assert seen["apply_enabled"]
    assert changed == []
    assert ctl.target.profile_run == "run3"
    assert b._run_combo.currentData() == "run3"
    assert _texts(b._run_combo) == [
        "#1 (run 5, overwrite)", "#2 (run 1, overwrite)",
        "#3 (run 2, overwrite)", "#4 (run 3, overwrite)",
        "#5 (run 4, overwrite)", "New run"]
    assert [e["id"] for e in _raw(p)["run_order"]] == [
        "run5", "run1", "run2", "run3", "run4"]


def test_the_window_buttons_at_the_ends_and_apply_greyed(qapp):
    from ui.dialogs.run_order_dialog import RunOrderDialog
    d = RunOrderDialog(["run1", "run2", "run3"],
                       description_for=DESCS.get, selected="run1")
    assert not d._up.isEnabled() and d._down.isEnabled()
    assert not d._apply.isEnabled()
    d._down.click()
    assert d.result_ids() == ["run2", "run1", "run3"]
    assert d._apply.isEnabled()
    assert d._list.item(1).text() == "#2 (run 1)"
    d._up.click()
    assert not d._apply.isEnabled()         # back where it started
    d._list.setCurrentRow(2)
    assert d._up.isEnabled() and not d._down.isEnabled()
    from ui.measurement_target_bar import RUN_DESCRIPTION_ROLE
    assert d._list.item(0).data(RUN_DESCRIPTION_ROLE) == DESCS["run1"]
    assert d.windowTitle() == "Change Order"
    d.deleteLater()


def test_a_stale_order_is_dropped_and_told_once(bar, monkeypatch, qapp):
    b, ctl, p = bar
    proj = ctl.project_or_none()
    proj.set_run_order(["run5", "run4", "run3", "run2", "run1"])
    b.refresh()
    assert _texts(b._run_combo)[0] == "#1 (run 5, overwrite)"
    told = []
    monkeypatch.setattr(type(b), "_show_message",
                        lambda self, t, body: told.append(t))
    m = proj.run("run3").load_meta()
    m.uid = "someone-else"                   # run3 is not the run stored
    proj.run("run3").save_meta(m)
    b.refresh()
    b.refresh()
    qapp.processEvents()
    assert told == ["Your runs are listed by number again"]
    assert _texts(b._run_combo)[0] == "Run 1 (overwrite)"
    assert "run_order" not in _raw(proj)


def test_f9_every_row_selects_that_runs_own_folder(bar, monkeypatch):
    """F9: after a reorder, choosing row i must select the run shown in row i,
    and the folder used must be that run's own. Catches any index-based
    shortcut between the list and the runs."""
    from core.measurement_target import resolve_run
    b, ctl, p = bar
    proj = ctl.project_or_none()
    order = ["run4", "run2", "run5", "run1", "run3"]
    proj.set_run_order(order)
    b.refresh()
    c = b._run_combo
    for i, rid in enumerate(order):
        c.setCurrentIndex(i)
        assert c.itemText(i) == f"#{i + 1} (run {rid[3:]}, overwrite)"
        assert ctl.target.profile_run == rid
        run = resolve_run(proj, ctl.target)
        assert run.dir.name == rid
        assert run.dir == proj.root / "runs" / rid
        assert run.load_meta().description == DESCS[rid]


def test_the_run_description_label_keeps_the_real_run_number(qapp, tmp_path,
                                                             monkeypatch):
    """Knut: the Run Description field still uses the actual run number."""
    from core.argyll_runner import ArgyllRunner
    from core.file_manager import FileManager
    from core.settings import AppSettings
    from ui.measurement_target_bar import MeasurementTargetController
    from ui.tabs.tab_chart import TabChart

    class _Settings(AppSettings):
        def get(self, key, default=None):
            if key == "custom_output_path":
                return str(tmp_path)
            return super().get(key, default)

    st = _Settings()
    fm = FileManager(st)
    fm.set_target_name("Order-Tab")
    project = fm.project()
    project.new_run()
    project.new_run()
    project.set_run_order(["run3", "run1", "run2"])
    ctl = MeasurementTargetController(fm)
    widget = TabChart(ArgyllRunner(st), fm, st, None)
    widget.set_target_controller(ctl)
    ctl.set_profile_run("run3")
    widget._refresh_target_text()
    assert widget._manual_run_desc_lbl.text() == "Run 3 Description:"
    assert ctl.run_positions()["run3"] == 1
    widget.deleteLater()


def test_the_chart_load_picker_uses_the_same_places(tmp_path, qapp):
    from ui.tabs.tab_chart import TabChart
    p = _project(tmp_path)
    p.set_run_order(["run3", "run1", "run4", "run2"])
    (p.runs_root / "run7").mkdir()
    peek = peek_project(p.root)

    class _Self:
        _target_ctl = None
        _run_label = staticmethod(TabChart._run_label)

        def _is_verification_target(self):
            return False
    picker, _ = TabChart._build_run_picker(_Self(), peek)
    texts = [picker.itemText(i) for i in range(1, picker.count())]
    assert texts == ["#1 (run 3)", "#2 (run 1)", "#3 (run 4)", "#4 (run 2)",
                     "Run 7"]


# ---------------------------------------------------------------------------
# Review fixes (2026-12-01)
# ---------------------------------------------------------------------------
def test_the_delete_help_says_last_run_in_the_list(bar):
    """The Delete (i) said ChromIQ moves to "the last run in the project";
    with a custom order it lands on the last run IN THE LIST, so the help
    says that (true for both: without an order the list is number order)."""
    b, _ctl, _p = bar
    body = b._delete_tip._body
    assert "moves to the last run in the list" in body
    assert "last run in the project" not in body


def _order_of_four(tmp_path):
    p = _project(tmp_path)
    p.set_run_order(["run3", "run1", "run4", "run2"])
    return p


def test_apply_never_writes_over_an_unreadable_meta(tmp_path):
    """Review SHOULD: `load_meta` answers an unreadable meta.json with a
    fresh RunMeta, and Apply used to save that over the file, for a
    display-only order. The file stays as it was; the order still fits."""
    p = _project(tmp_path)
    m2 = p.run("run2").meta_path
    m2.write_text('{"description": "Epson Matte", "trunc', encoding="utf-8")
    before = m2.read_bytes()
    p.set_run_order(["run3", "run1", "run4", "run2"])
    assert m2.read_bytes() == before
    entry = next(e for e in _raw(p)["run_order"] if e["id"] == "run2")
    assert entry["uid"] == ""
    again = Project.load(p.root)
    assert again.ordered_run_ids() == ["run3", "run1", "run4", "run2"]
    # the chart-load picker reads it the same way: one "#" per run everywhere
    assert dict(peek_project(p.root).run_positions) == again.run_positions()


def test_an_editor_chart_applied_into_a_run_keeps_its_uid(tmp_path):
    """Review SHOULD: the patch-set editor's Apply copies the editor's
    meta.json over the run's, which erased the run's uid, so a reordered
    project fell back to number order and blamed an older ChromIQ."""
    import shutil
    from core.file_manager import keep_run_uid
    p = _order_of_four(tmp_path)
    run = p.run("run4")
    uid = run.load_meta().uid
    editor_meta = tmp_path / "editor-meta.json"
    editor_meta.write_text(json.dumps({"editor_recipe": {"x": 1},
                                       "uid": "another-runs-uid"}),
                           encoding="utf-8")
    with keep_run_uid(run):
        shutil.copy(editor_meta, run.meta_path)
    raw = json.loads(run.meta_path.read_text(encoding="utf-8"))
    assert raw["uid"] == uid and raw["editor_recipe"] == {"x": 1}
    again = Project.load(p.root)
    assert again.ordered_run_ids() == ["run3", "run1", "run4", "run2"]
    assert again.forget_stale_run_order() is False


def test_the_editor_apply_goes_through_keep_run_uid():
    import inspect
    from ui.tabs.tab_chart import TabChart
    src = inspect.getsource(TabChart._import_applied_chart)
    i = src.index("shutil.copy(src_meta, run.meta_path)")
    assert "with keep_run_uid(run):" in src[max(0, i - 400):i]


def test_a_project_of_a_newer_chromiq_is_not_rewritten_by_a_refresh(tmp_path):
    """Review SHOULD: dropping a stale order writes project.json from a bar
    refresh; a project a newer ChromIQ wrote is never rewritten that way
    (as `set_print_setting`). The list still falls back."""
    from core.file_manager import SCHEMA_VERSION
    p = _order_of_four(tmp_path)
    data = _raw(p)
    data["schema_version"] = SCHEMA_VERSION + 1
    data["run_order"] = [{"id": "run3", "uid": "a newer form"}]
    p.manifest_path.write_text(json.dumps(data), encoding="utf-8")
    before = p.manifest_path.read_bytes()
    newer = Project.load(p.root)
    assert newer.schema_too_new
    assert newer.ordered_run_ids() == RUNS
    assert newer.forget_stale_run_order() is False
    assert p.manifest_path.read_bytes() == before
