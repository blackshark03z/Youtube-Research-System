# Research System

This repository is the Phase 3 implementation target for the Research System Shared Core.

The repository contains infrastructure only. Market Discovery, Competitor Research, Topic Decision, Content Development, and Production Handoff are module boundaries with readiness placeholders; their business implementations are not migrated in Phase 3.

## Run

```text
python -m research_system --version
python -m research_system status
```

## Test suites

```text
powershell -ExecutionPolicy Bypass -File .\scripts\run_fast_tests.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\run_slow_tests.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\run_all_tests.ps1
```

All Phase 3 tests are offline. No API key is required.

## Configuration

Precedence is explicit runtime argument, environment variable, config file, then documented default. `YOUTUBE_API_KEY` is the recommended compatibility input. Legacy `youtube_api_key.txt` support exists only for wrappers and is never copied into this repository.

## Scope boundary

This repository does not contain YouTube Auto, a production pipeline, Learning System code, a database, a UI, or live API acceptance workflows.

