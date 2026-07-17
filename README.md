# Research System

This repository contains the complete internal Research System through Phase 6.

Market Discovery, Competitor Research, Topic Decision, Content Development, and Production Handoff are ready.

## Run

```text
python -m research_system --version
python -m research_system status
python -m research_system discover topic-scan --help
python -m research_system discover market-scan --help
python -m research_system competitor video-probe --help
python -m research_system competitor dataset-build --help
python -m research_system topic decide --help
python -m research_system content project-create --help
python -m research_system handoff export --help
```

## Test suites

```text
powershell -ExecutionPolicy Bypass -File .\scripts\run_fast_tests.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\run_slow_tests.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\run_all_tests.ps1
```

All default tests and Phase 6 acceptance are offline. No API key or LLM provider is required.

## Configuration

Key precedence is repeated explicit runtime arguments, `YOUTUBE_API_KEYS`, `YOUTUBE_API_KEY`, config JSON, then the ignored legacy key file in compatibility paths. No key is copied into this repository.

## Scope boundary

YouTube Auto remains an unchanged external Production System. Learning System, rendering, upload automation, database migration, and public release remain out of scope. The Collector UI is retained only as a compatibility entry point.
