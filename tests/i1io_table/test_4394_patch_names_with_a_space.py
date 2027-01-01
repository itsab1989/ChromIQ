"""4.3.94 (crismi2, issue #129, 2026-12-05): an i1iO chart whose patch names hold a space.

His chart was built with a Strip pattern like ``" ,0-9,@-9"``, so its patches are ``"0 1"`` to
``"0 49"``, ``"1 1"`` and so on. ArgyllCMS writes such a name quoted in the ``.ti2``
(``1 "0 22" ...``) and reads it whole; ChromIQ split the rows on whitespace in several places,
so the helper's goto went to ``"0"`` (patch_not_found, the row stopped at patch 22), the preview
had no expected colours (black, a big dE) and the save rejected every reading.

The simulated helper now reads its chart as the helper does (a quoted name is one field), takes a
goto's whole name, and holds after a reading far from the row chart's placeholder (the real
helper's WERR_TH check without -S), which is what made the goto necessary at a vivid patch.
"""
from __future__ import annotations

import json
import shutil

import pytest

from core.cgats_row import split_row
from tests.i1io_table import job_harness as H
from tests.i1io_table import reader_sim as RS
from tests.i1io_table.test_hex_patches import _build_chart
from workflow.i1io.table import job as J

#: the tester's patch 21 reading (XYZ), dE 102 from the row chart's placeholder 50/50/50
YELLOW = (36.6041, 50.3791, 4.4537)
SPACED = " ,0-9,@-9"


@pytest.fixture(scope="module")
def charts(tmp_path_factory):
    out = {}
    for name, kw in (("default", {}), ("spaced", {"strip_pattern": SPACED})):
        out[name] = _build_chart(tmp_path_factory.mktemp(f"names_{name}"), 300, **kw)
    return out


def _table_rows(path):
    """(fields, rows) of a CGATS file's first table, each row split as ArgyllCMS reads it."""
    text = path.read_text(encoding="utf-8", errors="replace")
    head, rest = text.split("BEGIN_DATA_FORMAT", 1)
    fields = rest.split("END_DATA_FORMAT", 1)[0].split()
    body = text.split("\nBEGIN_DATA\n", 1)[1].split("\nEND_DATA", 1)[0]
    return fields, [split_row(ln) for ln in body.splitlines() if ln.strip()]


def _sitting(tmp_path, folder, sheet, opts=("-p",)):
    from core.file_manager import Run
    run = Run.for_dir(tmp_path / "Target" / "runs" / "run1")
    run.dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(next(folder.glob("*.ti2")), run.chart_ti2)
    row1 = sheet["pages"][0]["strips"][0]["patches"]
    vivid = {row1[21]["loc"]: YELLOW}
    job, sim, helper, _r = RS.make_reading_job(tmp_path / "job", sheet=sheet, run=run,
                                               aims=H.demo_aims(sheet),
                                               ask_after_each_step=False,
                                               faults={"vivid": vivid})
    assert job.set_options(list(opts)).ok
    p = H.Person(job, sim, {J.Confirm.FRONT_CHOICE: "go on"})
    for s in ("open", "calibrate", "align"):
        r = p.drive(getattr(job, s)())
        assert r.ok, (s, r.reason, r.detail)
    if job.front_need is not None:
        assert p.drive(job.creep()).ok
    return job, sim, helper, run, p, row1


@pytest.mark.parametrize("name", ["default", "spaced"])
def test_a_row_with_a_vivid_patch_is_read_to_its_end_and_every_reading_is_saved(
        charts, name, tmp_path):
    folder, sheet = charts[name]
    job, sim, helper, run, p, row1 = _sitting(tmp_path, folder, sheet)
    if name == "spaced":
        assert row1[0]["loc"] == "0 1" and row1[21]["loc"] == "0 22"
    try:
        r = p.drive(job.read_row())
        assert r.ok, (r.reason, r.detail)
        assert r.detail.get("read") == len(row1)
        # the helper held after the yellow (no -S) and the job's goto went to the WHOLE name
        assert helper.holds == 1
        log = job.diag.log_path.read_text(encoding="utf-8")
        gotos = [json.loads(ln.split("cmd ", 1)[1]) for ln in log.splitlines()
                 if '"cmd": "goto"' in ln and "cmd {" in ln]
        assert {"cmd": "goto", "patch": row1[22]["loc"]} in gotos
        assert "patch_not_found" not in log
        m = job.measurement()
        assert m.ok, (m.reason, m.detail)
        s = job.save()
        assert s.ok, (s.reason, s.detail)
    finally:
        job.close()
    fields, rows = _table_rows(run.measurement_ti3)
    li = fields.index("SAMPLE_LOC")
    assert all(len(r) == len(fields) for r in rows)
    assert [r[li].strip('"') for r in rows if r[li].strip('"') in {q["loc"] for q in row1}] \
        and {r[li].strip('"') for r in rows} >= {q["loc"] for q in row1}


@pytest.mark.parametrize("name", ["default", "spaced"])
def test_every_patch_of_the_chart_has_its_expected_colour(charts, name):
    """The preview's split and the row identity check (expected.expected_lab, the Measure tab's
    _table_chart_expected) read the chart: with a space in the names they found none."""
    from workflow.i1io.expected import expected_lab
    folder, sheet = charts[name]
    ti2 = next(folder.glob("*.ti2"))
    lab, why = expected_lab(ti2)
    locs = {q["loc"] for pg in sheet["pages"] for st in pg["strips"] for q in st["patches"]}
    assert why == "" and set(lab) >= locs


@pytest.mark.parametrize("name", ["default", "spaced"])
def test_the_measure_tab_finds_the_expected_colour_of_every_patch(charts, name):
    """The table window's preview split takes each patch's expected XYZ from here; without one
    it showed black and a big dE (crismi2)."""
    from ui.tabs.tab_measure import TabMeasure
    folder, sheet = charts[name]
    out = TabMeasure._table_chart_expected(next(folder.glob("*.ti2")))
    locs = {q["loc"] for pg in sheet["pages"] for st in pg["strips"] for q in st["patches"]}
    assert set(out) >= locs and all(len(v) == 3 for v in out.values())


def test_the_simulated_helper_reads_its_chart_as_argyll_does(tmp_path):
    from workflow.i1io.table import reader as rd
    ti2 = tmp_path / "r.ti2"
    rd.write_ti2(ti2, [(1, "0 1"), (2, "0 22"), (3, "A1")])
    assert RS._read_ti2(ti2) == [("1", "0 1"), ("2", "0 22"), ("3", "A1")]


class _PlainSplit:
    """What every reader did before 4.3.94: ``str.split()`` (core.cgats_row's pattern swapped)."""
    @staticmethod
    def findall(s):
        return s.split()


class _OldReaderSplit:
    """reader.read_ti3_spectra before 4.3.94: every quote made a space, then ``split()``."""
    @staticmethod
    def findall(s):
        return s.replace('"', " ").split()


def _written(root):
    """{relative path: bytes} of every file under *root*. A row's ``.readings.csv`` has a
    ``seconds`` column (how long each reading took, the wall clock): it is blanked. So is the
    minute in ``reach.json``: the two sittings may lie on either side of a full minute (gate of
    4.3.148)."""
    import csv
    import io
    import re
    out = {}
    for f in sorted(root.rglob("*")):
        if not f.is_file():
            continue
        data = f.read_bytes()
        if f.name.endswith(".readings.csv"):
            rows = list(csv.reader(io.StringIO(data.decode("utf-8"))))
            s = rows[0].index("seconds")
            for r in rows[1:]:
                r[s] = ""
            buf = io.StringIO()
            csv.writer(buf).writerows(rows)
            data = buf.getvalue().encode("utf-8")
        elif f.name == "reach.json":
            data = re.sub(rb'"\d{4}-\d\d-\d\d \d\d:\d\d"', b'"(minute)"', data)
        out[str(f.relative_to(root))] = data
    return out


def _minute(which, real):
    """``time.strftime`` with another minute for each of the two sittings."""
    def strftime(fmt, *a):
        if fmt == "%Y-%m-%d %H:%M":
            return "2026-11-17 14:00" if which == "new" else "2026-11-17 14:01"
        return real(fmt, *a)
    return strftime


def test_default_names_write_every_file_byte_identical_to_the_old_splitting(
        charts, tmp_path, monkeypatch):
    """The same sitting (a row with the vivid patch, the measurement, Save) with the new parser
    and with the old whitespace split: every file in the run and the session folders is the
    same, byte for byte."""
    from core import cgats_row
    from workflow.i1io.table import reader as rd
    folder, sheet = charts["default"]
    from workflow.i1io.table import reach
    out = {}
    for which in ("new", "old"):
        # the minute turns between the two sittings, every time
        monkeypatch.setattr(reach.time, "strftime", _minute(which, reach.time.strftime))
        if which == "old":
            monkeypatch.setattr(cgats_row, "_FIELD", _PlainSplit())
            monkeypatch.setattr(rd, "_CGATS_FIELD", _OldReaderSplit())
            monkeypatch.setattr(RS, "split_row", str.split)
        sim_clock = tmp_path / which
        job, sim, helper, run, p, row1 = _sitting(sim_clock, folder, sheet)
        try:
            assert p.drive(job.read_row()).ok
            assert job.measurement().ok and job.save().ok
        finally:
            job.close()
        out[which] = _written(sim_clock)
    assert set(out["new"]) == set(out["old"])
    assert any(k.endswith(".ti3") for k in out["new"]) and len(out["new"]) > 5
    diff = [k for k in out["new"] if out["new"][k] != out["old"][k]]
    assert not diff, diff
