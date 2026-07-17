# Phase 6 Migration Plan

Status: IMPLEMENTED

Baseline: `88c6ca5b775e603b0b67f75ae82fd56df911d0c5` / `phase5-market-competitor-v0.3.0`

Target: `phase6-content-handoff` / version `0.4.0`

## Sequence

1. Verify baseline, canonical checksums, secrets, compile, fast/slow tests, and Phase 4/5 parity.
2. Freeze Collector R4A3C workspace, project, workflow, parser, transaction, prompt, and export behavior.
3. Migrate the read-only R4A3C engine under `content_development/legacy` with package-relative imports.
4. Add operator-authoritative Topic Decision and versioned audit history.
5. Add canonical project manifests beside unchanged legacy `project.json` files.
6. Add Research Pack, Evidence Ledger, package locking, retention, narration, red-team, and final-content services.
7. Add a fail-closed, versioned three-file Production Handoff.
8. Add unified CLI commands and retain `scripts/ui_server.py` as a compatibility wrapper.
9. Prove parity, multi-channel isolation, PRODUCE/HOLD/REJECT flows, schemas, checksums, and rollback.

No existing workspace is moved or rewritten. YouTube Auto is not imported or invoked.
