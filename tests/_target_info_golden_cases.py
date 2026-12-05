"""Chart builds through `ChartCreator` whose every written file is compared
with what ChromIQ 4.3.93 wrote for the same build (review of 4.3.94, M5).

Shared by `tests/test_4394_target_information.py` and the script that made
the reference hashes (`tests/data/target_info_4393_golden.json`), which ran
this module against a checkout of v4.3.93 itself. So it must import nothing
that 4.3.93 did not have, and sets no ChartParams field 4.3.93 did not know.

Every text carries one of the four new names in braces, `{printer}`: with
the fields empty they must print as typed, as 4.3.93 printed them.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

TI1 = (
    "CTI1\n\nDESCRIPTOR \"golden\"\nORIGINATOR \"golden\"\n"
    "COLOR_REP \"RGB\"\n\nNUMBER_OF_FIELDS 7\nBEGIN_DATA_FORMAT\n"
    "SAMPLE_ID RGB_R RGB_G RGB_B XYZ_X XYZ_Y XYZ_Z\nEND_DATA_FORMAT\n\n"
    "NUMBER_OF_SETS {n}\nBEGIN_DATA\n{rows}\nEND_DATA\n")

CMYK_TI1 = (
    "CTI1\n\nDESCRIPTOR \"golden\"\nORIGINATOR \"golden\"\n"
    "COLOR_REP \"CMYK\"\n\nNUMBER_OF_FIELDS 8\nBEGIN_DATA_FORMAT\n"
    "SAMPLE_ID CMYK_C CMYK_M CMYK_Y CMYK_K XYZ_X XYZ_Y XYZ_Z\n"
    "END_DATA_FORMAT\n\nNUMBER_OF_SETS {n}\nBEGIN_DATA\n{rows}\nEND_DATA\n")


def _ti1(n: int = 60, cmyk: bool = False) -> str:
    rows = []
    for i in range(n):
        a, b, c = (i * 37) % 101, (i * 53) % 101, (i * 71) % 101
        if cmyk:
            rows.append(f"{i + 1} {a:.2f} {b:.2f} {c:.2f} {(i * 13) % 101:.2f}"
                        " 50.00 50.00 50.00")
        else:
            rows.append(f"{i + 1} {a:.2f} {b:.2f} {c:.2f} 50.00 50.00 50.00")
    return (CMYK_TI1 if cmyk else TI1).format(n=n, rows="\n".join(rows))


TEXT = "Golden {printer} / {ink} / {paper_type} / {media} {project}"

#: name -> (instrument, paper, recipe overrides, ChartParams extras, cmyk)
CASES = {
    "standard_notes": ("i1", "A4", {"clip_content_mode": "notes"}, {}, False),
    "standard_text_pdf": ("i1", "A4", {
        "clip_content_mode": "text", "clip_text": TEXT, "chart_text": TEXT,
        "export_pdf": True}, {}, False),
    "small_notes": ("i1", "148x210", {"clip_content_mode": "notes"}, {}, False),
    "cmyk_notes": ("i1", "A4", {"clip_content_mode": "notes"},
                   {"device_type": "4"}, True),
    "spectroscan_hex": ("SS", "A4", {"hflag": True}, {}, False),
    "i1io": ("IO2", "A4", {"chart_text": TEXT}, {}, False),
    "isis_band": ("XRISIS", "A4", {"isis_notes_band": True,
                                   "chart_text": TEXT}, {}, False),
}
# THE SAME BUILDS UNDER A JAPANESE PROJECT NAME (re-review R2): the band's
# profile name is drawn as 4.3.93 drew it; only the four values may use the
# CJK fallback face.
PROJECT = {}
for _base in ("standard_notes", "small_notes", "cmyk_notes",
              "spectroscan_hex", "isis_band"):
    CASES[_base + "_cjk_name"] = CASES[_base]
    PROJECT[_base + "_cjk_name"] = "写真テスト"


class _Runner:
    def run(self, tool, args, cwd, on_line=None, on_finish=None):
        if on_finish:
            on_finish(0)


class _FM:
    def __init__(self, root: Path) -> None:
        self.root, self._project = root, None

    def ensure_folder(self) -> Path:
        self.root.mkdir(parents=True, exist_ok=True)
        return self.root

    def clean_folder(self, exts):
        pass

    def project(self):
        from core.file_manager import Project
        if self._project is None:
            self._project = Project.create_or_load(self.root, self.root.name)
        return self._project

    def cwd_for_chart(self, *, cal_target: bool) -> Path:
        return self.project().current_run().ensure_dir()

    def chart_stem(self, *, cal_target: bool) -> str:
        return self.project().current_run().stem


class _Settings:
    def get(self, key, default=None):
        if key == "use_chromiq_layout_engine":
            return True
        return default


_BETA_MODULES = ("workflow.i1io.support", "workflow.isis.support")


def build(name: str, root: Path, **extra_params) -> dict:
    """Build case *name* into *root* (a new project folder); return
    ``{file name: sha256}`` of every file the build wrote in the run.

    The i1iO and i1iSis Betas are switched on for the build and put back as
    they were after it. Left on, they leaked into every later test file of
    the same worker: with the i1iO Beta latched on, the built-in presets list
    grows by Knut's three i1iO presets, and
    test_k45_presets_are_certified_from_profile_gamut.py failed on them
    (4.3.94 integration)."""
    import importlib
    saved = {}
    for mod in _BETA_MODULES:
        try:
            m = importlib.import_module(mod)
            saved[mod] = getattr(m, "_latched", None)
            m.set_enabled_for_this_process(True)
        except Exception:      # noqa: BLE001
            pass
    try:
        return _build(name, root, **extra_params)
    finally:
        for mod, value in saved.items():
            importlib.import_module(mod).set_enabled_for_this_process(value)


def _build(name: str, root: Path, **extra_params) -> dict:
    from workflow.chart_creator import ChartCreator, ChartParams
    from workflow.layout_engine.presets import LayoutRecipe
    instrument, paper, rk, pk, cmyk = CASES[name]
    root = root / PROJECT.get(name, "golden")   # the project name
    root.mkdir(parents=True, exist_ok=True)
    src = root.parent / f"{name}.ti1"
    src.write_text(_ti1(cmyk=cmyk), encoding="utf-8")
    recipe = LayoutRecipe(instrument=instrument, paper=paper, dpi=100,
                          seed=4394, randomize=True, **rk)
    params = ChartParams(
        instrument=instrument, paper=paper, is_manual=True, tiff_dpi=100,
        chart_date="2026-12-05", chart_notes="Notes {printer} {media}",
        run_description="Run {ink}", layout_recipe=recipe,
        **{**pk, **extra_params})
    c = ChartCreator(_Runner(), _FM(root), _Settings())
    done = []
    c.load_ti1_and_generate_preview(src, params, on_line=lambda _l: None,
                                    on_finish=done.append)
    run = c._file_mgr.project().current_run()
    out = {}
    for p in sorted(Path(run.dir).rglob("*")):
        if p.is_file() and p.name != "meta.json":
            data = p.read_bytes()
            if p.suffix in (".ti1", ".ti2"):     # its clock time, not its make
                data = b"\n".join(ln for ln in data.split(b"\n")
                                   if not ln.startswith(b'CREATED "'))
            out[str(p.relative_to(run.dir))] = hashlib.sha256(
                data).hexdigest()
    return out
