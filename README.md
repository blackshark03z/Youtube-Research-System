# RESEARCH

RESEARCH is the internal operator system for moving from market evidence to a validated production handoff.

The operator workflow is: select a portfolio/channel, collect market and competitor evidence, record PRODUCE/HOLD/REJECT, create a content project, complete and validate the package, then export exactly:

- `content.md`
- `publishing_package.md`
- `production_handoff.json`

## Start

```text
python -m venv .venv
.venv\Scripts\python -m pip install .
.venv\Scripts\python -m research_system status
```

See `docs/QUICKSTART.md`, `docs/OPERATOR_PLAYBOOK.md`, and `docs/CLI_REFERENCE.md`.

## Validate

```text
powershell -ExecutionPolicy Bypass -File .\scripts\run_all_tests.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\run_phase7_offline_acceptance.ps1
```

All default acceptance runs offline. Live YouTube checks run only when `YOUTUBE_API_KEY` or `YOUTUBE_API_KEYS` is supplied at runtime.

## Boundaries

This is an internal release. YouTube Auto remains an unchanged external Production System. Learning System, TTS, image generation, rendering, upload automation, analytics ingestion, and public publication are not included.
