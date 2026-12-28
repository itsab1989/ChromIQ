"""4.3.134 (Sebastian, 2026-12-28): the Report Scope and the Measurement Inspector name the
measurement condition and the others kept from the same scan. No figure and no limit changes."""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from tests.test_i1pro3_conditions_verification import TI3, _pair, _run, _ti3, _verification
from workflow import i1pro3_conditions as ic
from workflow import measurement_report as MR


@pytest.fixture
def qapp():
    from PyQt6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _scope(*reports):
    from ui.dialogs.measurement_report_dialog import MeasurementReportDialog as D
    return D._conditions_scope_html(list(reports))


def _partial(main, cond):
    full = _pair(main, cond, "84")
    p = ic.partial_sibling_path(main, cond)
    full.rename(p)
    return p


def test_the_report_names_the_condition_and_the_others(tmp_path):
    v = _verification(_run(tmp_path, built_from="M0"))
    plain = MR.build_report(v)
    assert _scope(plain) == ""                                       # one condition: as before
    assert plain.pop("conditions") == {"judged": "M0", "also": [], "partly": []}
    _pair(v, "M1", "84"), _pair(v, "M2", "86")
    rep = MR.build_report(v)
    assert rep["conditions"] == {"judged": "M0", "also": ["M1", "M2"], "partly": []}
    assert {k: x for k, x in rep.items() if k != "conditions"} == plain   # no figure changes
    html = _scope(rep)
    assert "Measurement condition:" in html and "M0 (" in html and "also measured: M1, M2" in html


def test_a_verification_of_an_m1_profile_says_m1(tmp_path):
    v = _verification(_run(tmp_path, built_from="M1"))
    _pair(v, "M1", "84"), _pair(v, "M2", "86")
    assert MR.build_report(v)["conditions"] == {"judged": "M1", "also": ["M0", "M2"], "partly": []}


def test_a_measurement_made_in_m1_alone_is_named_too(tmp_path):
    p = _ti3(tmp_path / "x.ti3", head='KEYWORD "MEASUREMENT_CONDITION"\nMEASUREMENT_CONDITION "M1"')
    html = _scope(MR.build_report(p))
    assert "M1 (" in html and "also measured" not in html


def test_a_recorded_m0_is_named_beside_a_dual_scan(tmp_path):
    dual = _verification(_run(tmp_path, built_from="M0"))
    _pair(dual, "M1", "84"), _pair(dual, "M2", "86")
    m0 = _ti3(tmp_path / "m0.ti3", head='KEYWORD "MEASUREMENT_CONDITION"\nMEASUREMENT_CONDITION "M0"')
    none = _ti3(tmp_path / "none.ti3", head="")
    d, a, n = (MR.build_report(x) for x in (dual, m0, none))
    assert _scope(a) == _scope(a, a) == _scope(a, n) == _scope(n) == ""     # only M0: the page as it was
    assert "conditions" not in n
    html = _scope(d, a)
    assert "not recorded" not in html and html.count("M0 (") == 2
    html = _scope(d, a, n)
    assert html.count("not recorded") == 1 and html.count("Measurements: 1") == 3


def test_some_patches_only_and_old_reports(tmp_path):
    v = _verification(_run(tmp_path, built_from="M0"))
    _partial(v, "M1"), _partial(v, "M2")
    rep = MR.build_report(v)
    assert rep["conditions"]["partly"] == ["M1", "M2"]
    assert "for some of the patches: M1, M2" in _scope(rep)
    html = _scope(rep, {"chart": "saved before"})
    assert "not recorded" in html and html.count("Measurements: 1") == 2


def test_the_inspector_has_the_row(tmp_path, qapp):
    from types import SimpleNamespace

    from ui.dialogs import ti3_info_dialog as T
    dialog = next(c for c in vars(T).values() if isinstance(c, type) and "_populate" in vars(c))
    v = _verification(_run(tmp_path, built_from="M0"))

    class Stop(Exception):
        pass

    def rows(keywords={"MEASUREMENT_CONDITION": "M0"}):
        got = {}

        def second():
            raise Stop
        me = SimpleNamespace(_clear_grid=lambda: None, _resolve_text_colors=lambda: ("", ""),
                             _section=lambda *a: None, _second_section=second,
                             _row_kv=lambda k, val, h: got.update({k: (val, h)}))
        data = SimpleNamespace(path=v, keywords=keywords, n_patches=3,
                               has_spectral=False)
        with pytest.raises(Stop):
            dialog._populate(me, SimpleNamespace(data=data))
        return got
    assert "Also measured" not in rows() and "Measurement condition" not in rows({})
    _pair(v, "M1", "84")
    _partial(v, "M2")
    val, tip = rows()["Also measured"]
    first, second = val.splitlines()
    assert first.startswith("M1 (") and "M2" in second and "some of the patches" in second
    assert "Build Profile" in tip
    assert rows({})["Measurement condition"][0].startswith("M0 (")   # a file that names none, with M1 beside it


def test_the_explanation_uses_the_names_the_app_shows():
    import json
    from pathlib import Path
    names = ("Build Profile", "Build from", "Preferences", "Beta",
             "X-Rite i1Pro 3 and i1Pro 2: keep M0, M1 and M2 from every scan")
    files = sorted((Path(__file__).resolve().parents[1] / "data" / "i18n").glob("*.json"))
    assert len(files) >= 13
    for f in files:
        d = json.loads(f.read_text(encoding="utf-8"))
        text = next(v for k, v in d.items()
                    if k.startswith("These are the same patches in the other measurement"))
        for n in names:
            assert d[n] in text, (f.stem, n)


def test_no_path_no_guess(tmp_path):
    assert ic.conditions_held(None) == ("", [], [])
    p = tmp_path / "x.ti3"
    p.write_text(TI3.format(w="85", head=""), encoding="latin-1")
    assert ic.conditions_held(p) == ("", [], [])
