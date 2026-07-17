# Research System

This repository contains the Research System Shared Core and Phase 5 Market Discovery / Competitor Research migrations.

Topic Scan, Market Scan, Video Probe, and Dataset Build are ready. Topic Decision, Content Development, and Production Handoff remain not migrated.

## Run

```text
python -m research_system --version
python -m research_system status
python -m research_system discover topic-scan --help
python -m research_system discover market-scan --help
python -m research_system competitor video-probe --help
python -m research_system competitor dataset-build --help
```

## Test suites

```text
powershell -ExecutionPolicy Bypass -File .\scripts\run_fast_tests.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\run_slow_tests.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\run_all_tests.ps1
```

All default tests are offline. No API key is required. Live Phase 5 acceptance is conditional.

## Configuration

Key precedence is repeated explicit runtime arguments, `YOUTUBE_API_KEYS`, `YOUTUBE_API_KEY`, config JSON, then the ignored legacy key file in compatibility paths. No key is copied into this repository.

## Scope boundary

This repository does not contain YouTube Auto, a production pipeline, Learning System code, a database, a UI, or live API acceptance workflows.
