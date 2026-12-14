#!/usr/bin/env python3
"""Write the built-in presets' metric certificates (#182, Knut 6045500910,
answer 5). RUN AT EVERY RELEASE, after the version bump:

    python scripts/make_preset_certificates.py          # writes the file
    python scripts/make_preset_certificates.py --check  # exit 1 if stale

For every built-in Create Chart preset it works out, from scratch, which of
the report's metrics the preset's chart can answer
(`workflow.preset_eligibility.chart_row_values`, laid out as the presets
window lays it out), and stores that answer keyed by the preset's hash and
this ChromIQ's version in ``data/preset_certificates.json``. The installed app
then reads the answer instead of laying the chart out again; a preset whose
hash or version does not match is worked out as before.

Built-in recipes depend on one setting ("i1Pro: ChromIQ clip style"), so both
of its values are certified. Settings are sandboxed: nothing here reads or
writes the user's preferences.

k45 (Knut #182 6060464553, beta 15): every built-in preset that can be laid
out again is ALSO certified laid out FROM PROFILE GAMUT, the preset giving the
layout and the colours coming from the gamut of a representative printer
profile plus the 8 cube corners (`preset_certificates.gamut_variant_values`,
profile `preset_certificates.GAMUT_PROFILE_REL`: Basti's Epson ET-8550 on
Epson Premium Semigloss, a real glossy inkjet profile). Its answer is the
certificate's ``"gamut"`` part; the Manual answer stays as it was. The
prebuilt-files presets ("by Pharmacist") ship finished pages and get none.

4.3.94: a built-in group listed only while its Beta is on
(`ui.tabs.tab_chart.beta_gated_preset_groups`, today Knut's i1iO hexagon
presets) is certified too, after everything else, with that Beta on for the
process while ITS group is worked out and put back afterwards. Every other
certificate is worked out with every Beta off, as before.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
_SANDBOX = tempfile.TemporaryDirectory(prefix="chromiq-certificates-")
os.environ.setdefault("CHROMIQ_SETTINGS_FILE",
                      str(Path(_SANDBOX.name) / "settings.ini"))
os.environ.setdefault("CHROMIQ_PRESETS_DIR", str(Path(_SANDBOX.name) / "presets"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

OUT = ROOT / "data" / "preset_certificates.json"

#: The settings a built-in preset's recipe reads.
_VARIANTS = ({"i1pro_chromiq_clip_style": False},
             {"i1pro_chromiq_clip_style": True})


def _same_question_one_answer() -> None:
    """The gamut selection is asked once per patch count. 191 presets ask
    for only 111 different counts, all through the same profile, margin and
    intent, and `select_gamut_targets` is deterministic (its docstring), so
    the same arguments get the answer worked out the first time, as a deep
    copy. It was 97 % of this script's time (cProfile, 2026-11-22: 369 of
    397 s)."""
    import copy
    from workflow import gamut_target as GT
    real = GT.select_gamut_targets
    if getattr(real, "_certificates_memo", False):
        return
    answers: dict = {}

    def select(profile, count, margin, intent, **kw):
        key = (str(profile), count, margin, intent,
               tuple(sorted((k, str(v)) for k, v in kw.items())))
        if key not in answers:
            answers[key] = real(profile, count, margin, intent, **kw)
        return copy.deepcopy(answers[key])

    select._certificates_memo = True
    GT.select_gamut_targets = select


def _workers() -> int:
    """Processes that work the presets out side by side (speed round
    2026-12-14). Every preset is worked out on its own, from the same files
    and in the same state (clip-style variant, Beta switches) as when they
    are worked out one after another, so the answers are the same; the main
    process puts them together in the order one process meets them (the
    first preset of a hash wins, as before). ``CHROMIQ_CERT_WORKERS=1`` works
    everything out in this process, one after another, as before."""
    env = os.environ.get("CHROMIQ_CERT_WORKERS", "").strip()
    if env:
        return max(1, int(env))
    return max(1, min(4, (os.cpu_count() or 2) // 2))


def _rows_in_state(settings, variant: dict, group: "str | None") -> list:
    """The rows the walk sees for one clip-style *variant*: with every gated
    Beta off (*group* None), or with only *group*'s Beta on."""
    from ui.tabs.tab_chart import (beta_gated_preset_groups,
                                   verification_preset_rows)
    from workflow import preset_eligibility as PE
    for heading, beta in beta_gated_preset_groups():
        beta.set_enabled_for_this_process(group is not None and heading == group)
    for k, v in variant.items():
        settings.set(k, v)
    PE.clear_cache()
    return verification_preset_rows(settings)


def _certificate(row, digest: str, profile: Path, bin_dir, scratch: Path
                 ) -> "dict | None":
    from workflow import preset_certificates as PC
    from workflow import preset_eligibility as PE
    try:
        values = PE.chart_row_values(row.chart, row.recipe, lay_out=True)
    except Exception as exc:      # noqa: BLE001
        print(f"  {row.key}: cannot be checked ({exc})", file=sys.stderr)
        return None
    values = json.loads(json.dumps(values))
    transient = sorted({c.get("reason") for c in values.values()
                        if isinstance(c, dict)
                        and c.get("reason") in PE._NOT_CERTIFIABLE})
    if transient:
        # printtarg missing, refusing or too slow on THIS machine: an
        # answer about the tools, not the preset (beta-12 review)
        raise SystemExit(f"  {row.key}: not certified, the layout "
                         f"tools answered {transient}; fix ArgyllCMS "
                         "and run this again")
    answered = sorted(r for r, c in values.items()
                      if isinstance(c, dict) and c.get("value") is not None)
    cert = {"preset": row.key, "label": row.label,
            "answered": len(answered), "values": values}
    if row.relayoutable:
        # k45: the same preset laid out FROM PROFILE GAMUT
        g_values, g_patches = PC.gamut_variant_values(
            row.chart, row.recipe, profile, bin_dir,
            scratch / digest[:16])
        g_answered = sorted(
            r for r, c in g_values.items()
            if isinstance(c, dict) and c.get("value") is not None)
        cert["gamut"] = {"answered": len(g_answered),
                         "patches": g_patches, "values": g_values}
    return cert


#: A worker process's own state (see :func:`_worker_init`).
_W: dict = {}


def _worker_init(sandbox_root: str) -> None:
    """A worker process: its own sandboxed settings and presets folder (the
    parent's would be inherited through the environment), Qt offscreen, and
    the same one-question-one-answer memo as the parent."""
    d = Path(tempfile.mkdtemp(prefix="chromiq-cert-worker-", dir=sandbox_root))
    os.environ["CHROMIQ_SETTINGS_FILE"] = str(d / "settings.ini")
    os.environ["CHROMIQ_PRESETS_DIR"] = str(d / "presets")
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PyQt6.QtWidgets import QApplication
    _W["app"] = QApplication.instance() or QApplication([])
    from core.settings import AppSettings
    from tests.argyll_env import argyll_bin_dir
    from workflow import preset_certificates as PC
    PC.set_disabled(True)
    _same_question_one_answer()
    _W["settings"] = AppSettings()
    _W["profile"] = ROOT / PC.GAMUT_PROFILE_REL
    _W["bin_dir"] = argyll_bin_dir()
    _W["scratch"] = d / "gamut"
    _W["state"] = None
    _W["rows"] = None


def _worker_job(batch: list) -> list:
    """``[(order, digest, certificate)]`` for a batch of
    ``(order, variant index, group, row index, row key, digest)``."""
    out = []
    for order, vi, group, ri, key, digest in batch:
        if _W["state"] != (vi, group):
            _W["rows"] = _rows_in_state(_W["settings"], _VARIANTS[vi], group)
            _W["state"] = (vi, group)
        row = _W["rows"][ri]
        assert row.key == key, (row.key, key)   # the parent's list, the same
        try:
            cert = _certificate(row, digest, _W["profile"], _W["bin_dir"],
                                _W["scratch"])
        except SystemExit as exc:
            # a pool worker that raises SystemExit dies and leaves the pool
            # waiting for ever: hand the refusal to the parent instead
            raise _Refused(str(exc.code)) from None
        out.append((order, digest, cert))
    return out


class _Refused(Exception):
    """A preset the layout tools refused, carried out of a worker."""


def build() -> dict:
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])  # noqa: F841
    from core.settings import AppSettings
    from ui.tabs.tab_chart import (beta_gated_preset_groups,
                                   verification_preset_rows)
    from workflow import preset_certificates as PC
    from workflow import preset_eligibility as PE
    PC.set_disabled(True)             # never certify from a certificate
    _same_question_one_answer()
    settings = AppSettings()
    certs: dict = {}
    t0 = time.monotonic()
    from tests.argyll_env import argyll_bin_dir
    bin_dir = argyll_bin_dir()
    if bin_dir is None:
        raise SystemExit("ArgyllCMS is needed to certify the presets")
    profile = ROOT / PC.GAMUT_PROFILE_REL
    gamut_profile = {"file": profile.name,
                     "sha256": PC._sha_file(profile),
                     "margin": PC.GAMUT_MARGIN, "intent": PC.GAMUT_INTENT}
    scratch = Path(_SANDBOX.name) / "gamut"

    workers = _workers()
    jobs: list = []        # (order, variant, group, row index, key, digest), count
    answers: dict = {}     # order -> (digest, certificate)
    seen: set = set()
    later: dict = {}       # digest -> its later presets, (variant, group, row, key)

    def certify(group: "str | None") -> None:
        """Both clip-style variants; ``group`` limits it to one group. With
        one process each preset is worked out here and now, as before; with
        more, it is only listed here, in this order, and worked out below."""
        for vi, variant in enumerate(_VARIANTS):
            for k, v in variant.items():
                settings.set(k, v)
            PE.clear_cache()
            for ri, row in enumerate(verification_preset_rows(settings)):
                if not row.builtin or row.chart is None:
                    continue
                if group is not None and row.group != group:
                    continue
                digest = PC.preset_hash(row.chart, row.recipe)
                if workers <= 1:
                    if digest in certs:
                        continue
                    cert = _certificate(row, digest, profile, bin_dir, scratch)
                    if cert is not None:
                        certs[digest] = cert
                    continue
                if digest in seen:
                    later.setdefault(digest, []).append((vi, group, ri, row.key))
                    continue
                seen.add(digest)
                jobs.append(((len(jobs), vi, group, ri, row.key, digest),
                             PE.patch_count(row.chart)))

    # every preset a user with no Beta on is shown, worked out with every
    # Beta off, as before
    for _heading, beta in beta_gated_preset_groups():
        beta.set_enabled_for_this_process(False)
    certify(None)
    # 4.3.94: a group listed only while its Beta is on (Knut's i1iO hexagon
    # presets) is certified too, with that Beta on for THAT group only, as
    # its user lays it out; nothing else is worked out again
    for heading, beta in beta_gated_preset_groups():
        before = beta._latched
        beta.set_enabled_for_this_process(True)
        try:
            certify(heading)
        finally:
            beta._latched = before
    if workers > 1:
        # Worked out side by side; each worker puts itself in the state the
        # walk above was in for that preset (_rows_in_state). One patch count
        # to one process, so the gamut selection's memo still answers every
        # preset of that count once; the biggest batches first.
        by_count: dict = {}
        for job, n in jobs:
            by_count.setdefault(n, []).append(job)
        batches = [by_count[n] for n in sorted(
            by_count, key=lambda n: (-n * len(by_count[n]), n))]
        import multiprocessing as mp
        with mp.get_context("spawn").Pool(
                workers, initializer=_worker_init,
                initargs=(_SANDBOX.name,)) as pool:
            try:
                for part in pool.imap_unordered(_worker_job, batches):
                    for order, digest, cert in part:
                        answers[order] = (digest, cert)
            except _Refused as exc:
                raise SystemExit(str(exc)) from None
    for order in sorted(answers):     # the walk's order: the first one wins
        digest, cert = answers[order]
        if cert is None:
            # one process would have tried the hash's next preset: so does
            # this one, here, in the state the walk met it in
            for vi, group, ri, key in later.get(digest, ()):
                row = _rows_in_state(settings, _VARIANTS[vi], group)[ri]
                assert row.key == key, (row.key, key)
                cert = _certificate(row, digest, profile, bin_dir, scratch)
                if cert is not None:
                    break
            for heading, beta in beta_gated_preset_groups():
                beta.set_enabled_for_this_process(False)
        if cert is not None:
            certs[digest] = cert
    PE.clear_cache()
    print(f"{len(certs)} certificates in {time.monotonic() - t0:.1f} s "
          f"({workers} process(es))")
    return {"code_version": PC.code_version(),
            "note": "Written by scripts/make_preset_certificates.py at release "
                    "time; see workflow/preset_certificates.py.",
            "gamut_profile": gamut_profile,
            "certificates": dict(sorted(certs.items()))}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true",
                    help="exit 1 when the shipped file is not what this "
                         "ChromIQ would write")
    args = ap.parse_args()
    data = build()
    if args.check:
        try:
            old = json.loads(OUT.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            old = {}
        same = (old.get("code_version") == data["code_version"]
                and old.get("gamut_profile") == data["gamut_profile"]
                and old.get("certificates") == data["certificates"])
        print("certificates are current" if same else
              "certificates are STALE: run scripts/make_preset_certificates.py")
        return 0 if same else 1
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
