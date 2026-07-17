# Phase 5 Test Report

Date: 2026-07-17

## Results

- Fast/default offline suite: `134 passed, 39 subtests passed`.
- Slow durability suite: `2 passed`.
- Compile check: PASS for `src`, `tests`, `tests_slow`, and both Phase 5 wrappers.
- Canonical parity: PASS; canonical Market Scanner and Dataset v1.1.2 modules executed from read-only snapshots.
- Unified CLI/status/help: PASS.
- Legacy wrapper delegation/stderr isolation: PASS.
- Frozen schema validation: PASS for all Phase 5 record and manifest types.
- Conditional live acceptance: `SKIPPED_NO_API_KEY`.

## Coverage

Coverage includes parsing, deduplication, filters, canonical formulas/rounding/order, hidden subscribers, asset failures, failed/partial manifests, snapshot outputs, resume mismatch, stable multi-channel identities, portable paths, Phase 4 service reuse, key-pool regression, and source-backed output contracts.

All default tests are offline. No YouTube Auto process or source was invoked.

## Rollback Finding

The clean Phase 4 worktree rehearsal exposed that `.gitignore` had excluded the source packages `shared/cache` and `shared/secrets` from the accepted Phase 4 commit. Phase 5 corrects the ignore rule and tracks those existing Shared Core packages. The Phase 5 rollback procedure documents the required foundation overlay when testing the historical Phase 4 tag in a clean worktree.

The final temporary-worktree rehearsal also forced LF checkout for checksum-sensitive schema/example files on Windows. Result: `103 passed, 37 subtests passed`, `2 slow passed`, and ancestor check PASS. The temporary worktree was removed.
