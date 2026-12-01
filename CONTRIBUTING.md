# Contributing to ChromIQ

Thank you for helping. ChromIQ is a PyQt6 GUI for ArgyllCMS printer
profiling, licensed under the AGPL-3.0 ([`LICENSE`](LICENSE)); the parts that
contain or are derived from ArgyllCMS are listed in [`NOTICE`](NOTICE). New
contributions are accepted under the AGPL-3.0 (or a licence compatible with it,
stated in the contributed files). Contributions are welcome as bug reports, ideas, translations and pull requests.

## Before you start

- **Bugs and ideas**: use the issue forms (see
  [`.github/SUPPORT.md`](.github/SUPPORT.md)). For a larger change, open an
  issue first so we can agree on the shape before you write much code.
- **Read [`CLAUDE.md`](CLAUDE.md).** Despite the name, it is the project's
  rulebook for people and coding agents alike: setup, the test suite, the Qt
  crash rules, translations, and the binding design specifications in
  `docs/design/`. Some parts describe the maintainer's own machine; follow
  their intent, not their paths.
- Working with a coding agent? It should read [`AGENTS.md`](AGENTS.md) first.

## Adding a measuring instrument

Support for a new instrument is one of the most valuable contributions, and
one of the largest. Please read
**[`docs/adding_an_instrument.md`](docs/adding_an_instrument.md)** before you
begin. It covers what to bring, how to find the facts about the instrument,
designing its chart, keeping ChromIQ's options open for it, every run type, the
Preferences > Beta option that keeps everyone else's ChromIQ unchanged, the
hardware rules, and the mistakes earlier reviews found. Its strict companion,
[`docs/adding_an_instrument_checklist.md`](docs/adding_an_instrument_checklist.md),
lists every step with the test that checks it. A prompt you can hand to your
coding agent is in
[`docs/adding_an_instrument_agent_prompt.md`](docs/adding_an_instrument_agent_prompt.md).
You own an instrument but do not program? Section 2 of the guide says how you
can help.

The maintainers cannot test hardware they do not own, so your report of what
you tested on the device is part of the pull request.

## Pull requests

- One topic per pull request, based on the current `master`.
- Every behaviour change comes with a test that fails before it and passes
  after it. Tests use invented data, no network and no real device.
- Run the release gate before you ask for review, and read the exit code from
  pytest itself, not through a pipe:

  ```bash
  source .venv/bin/activate
  QT_QPA_PLATFORM=offscreen pytest --runslow -n auto -q > /tmp/chromiq-gate.txt 2>&1
  echo "exit=$?"
  ```

  On Windows PowerShell:
  `$env:QT_QPA_PLATFORM='offscreen'; pytest --runslow -n auto -q > $env:TEMP\chromiq-gate.txt 2>&1; echo "exit=$LASTEXITCODE"`.
  A change to the profile engine (`workflow/profile_engine/`, its native
  helpers or its research benchmarks) needs the FULL gate: add `--runengine`
  to the same command. `python scripts/gate_tier.py` says which one a change
  needs.

- User-facing text goes through `tr()` into all 13 translation catalogues in
  `data/i18n/`, and new English text uses no em dash.
- New behaviour that a design specification covers is written there as
  "Awaiting confirmation"; a conflict with a specification is raised on GitHub
  first.
- Describe what changed, why, how you tested it (including in the real app,
  on screen), and anything you are unsure of.

Nothing here promises that a pull request will be merged, but following it
makes a review much shorter.
