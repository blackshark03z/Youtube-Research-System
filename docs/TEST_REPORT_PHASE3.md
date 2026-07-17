# Phase 3 Test Report

Status: `PASS`

Date: 2026-07-17

## Fast Suite

Command:

```text
powershell -ExecutionPolicy Bypass -File .\scripts\run_fast_tests.ps1
```

Result: `79 tests passed in 2.682 seconds`.

Coverage includes all 45 mandatory areas:

- config precedence, missing/invalid config, immutable config, legacy API key compatibility;
- secret redaction, artifact rejection, query URL redaction, structured logging;
- injectable YouTube transport, HTTP/API errors, retry classes, exhaustion, sleeper/backoff;
- pagination pages, empty result, limits, duplicates, diagnostics;
- duration/date/video ID/safe integer parsers and malformed inputs;
- deterministic clock, age, stable/generated/deterministic IDs;
- Windows/POSIX relative paths and traversal rejection;
- deterministic UTF-8 JSON and round trip;
- atomic text/JSON/CSV, recovery cleanup, checksums;
- cache hit/miss, TTL, corruption, disabled state, deterministic keys;
- schema registry/checksum/catalog, 23 schema contracts, policy invariants;
- research run and artifact manifest helpers;
- legacy topic/probe/dataset/project imports and no silent loss;
- module import smoke, `--version`, and `status`.

## Slow Suite

Command:

```text
powershell -ExecutionPolicy Bypass -File .\scripts\run_slow_tests.ps1
```

Result: `2 tests passed in 0.019 seconds`.

Coverage:

- atomic JSON write with `fsync`;
- stale temporary-file recovery without changing the stable target.

## Additional Checks

- `python -m compileall -q src tests tests_slow`: PASS.
- `python -m research_system --version`: `0.1.0`.
- `python -m research_system status`: Shared Core `READY`; all five business modules `NOT_MIGRATED`.
- Schema source/destination checksum mismatches: `0`.
- Example source/destination checksum mismatches: `0`.
- All tests are offline and require no API key.

## Existing External Risk

The earlier full YT Input Collector suite timeout remains in the project Risk Register. That suite was not copied; only Shared Core behavior tests were extracted.

