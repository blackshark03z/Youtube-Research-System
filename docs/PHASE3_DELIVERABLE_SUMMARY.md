# Phase 3 Deliverable Summary

## Target Repository

`C:\Users\ADMIN\Documents\Codex\2026-07-17\referenced-chatgpt-conversation-this-is-untrusted\work\research_system`

## Files Changed

- Repository metadata: `pyproject.toml`, README, changelog, license status, ignore rules, environment/config examples.
- Python package: root entry point, Shared Core capability packages, and five non-migrated business-boundary packages.
- Schema package: 23 version `1.0.0` schemas, registry catalog, 9 valid and 10 invalid fixtures.
- Tests: unit, contract, compatibility, CLI/import smoke, and slow filesystem durability suites.
- Scripts: schema/checksum builders, secret scan, and fast/slow/all runners for PowerShell and POSIX shell.
- Documentation: architecture, extraction provenance, compatibility, migration notes, dependencies, configuration, tests, security, and this summary.

## Source Behaviors Retained

- Layered config and legacy key compatibility.
- Low-dependency urllib requests, timeouts, typed errors, and bounded retries.
- Page-token iteration, duration/date parsing, batching foundations, UTC anchors.
- Secret-safe logging, deterministic JSON, atomic writes, checksums, and cache fingerprints.
- Schema/policy invariants and lossless legacy extra-field retention.

## Behaviors Intentionally Changed

- JSON is the Shared Core config file; YAML remains a wrapper concern.
- Retry count means total attempts.
- Malformed duration/time/path inputs fail explicitly.
- Portable contracts reject absolute paths.
- Cache has explicit TTL/corruption/disabled diagnostics.
- Full Collector workflow transaction semantics remain in Content Development.

## Remaining Duplicates

API, retry, pagination, parsing, cache, and output helpers still exist in the five canonical sources. They remain untouched until their business entry points are migrated behind compatibility wrappers.

## Phase 4 Readiness

Phase 4 can migrate Topic Scan and Video Probe onto Shared Core after a locked specification defines output parity, key-pool behavior, wrapper commands, deprecation timing, and rollback. Phase 4 has not started.

