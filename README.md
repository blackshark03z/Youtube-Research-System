# Research System

This repository contains the Research System Shared Core and Phase 4 Topic Scan / Video Probe migrations.

Topic Scan and Video Probe are ready. The rest of Market Discovery, Competitor Research, Topic Decision, Content Development, and Production Handoff remains not migrated.

## Run

```text
python -m research_system --version
python -m research_system status
python -m research_system discover topic-scan --help
python -m research_system competitor video-probe --help
```

## Test suites

```text
powershell -ExecutionPolicy Bypass -File .\scripts\run_fast_tests.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\run_slow_tests.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\run_all_tests.ps1
```

All default tests are offline. No API key is required. Live Phase 4 acceptance is conditional.

## Configuration

Key precedence is repeated explicit runtime arguments, `YOUTUBE_API_KEYS`, `YOUTUBE_API_KEY`, config JSON, then the ignored legacy key file in compatibility paths. No key is copied into this repository.

## Scope boundary

This repository does not contain YouTube Auto, a production pipeline, Learning System code, a database, a UI, or live API acceptance workflows.
