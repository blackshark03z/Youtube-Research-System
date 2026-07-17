# Phase 4 Test Report

Status: `PASS`

- Fast/offline suite: `101 passed`.
- Slow filesystem suite: `2 passed`.
- Compile check: passed.
- Frozen schema catalog: `23`, readiness `READY`.
- Canonical parity: exact for both legacy file sets and stdout.

The default suite is offline. It covers canonical-script parity, schema validation, deterministic runs, multi-query/Unicode input, date/minimum-duration behavior through parity, deduplication, empty search, hidden/missing subscriber data, partial channels, missing engagement metrics, video ID and URL parsing, deleted targets, insufficient baseline, failed manifests, key-source precedence, bounded quota/429/key rotation categories, exhaustion, wrapper warnings, CLI help/errors/status, atomic output, Windows/POSIX paths, and Phase 3 regression coverage.

Live acceptance result is `CONDITIONAL / SKIPPED_NO_API_KEY`; absence of a runtime key does not fail Phase 4. The PowerShell and POSIX scripts are present.

Legacy query-file input is not applicable because neither canonical script supports it. Recent-upload pagination is not invented: both canonical scripts request a single API page capped at 50. Repeated-page-token protection remains tested in Shared Core but is not used to change legacy selection.
