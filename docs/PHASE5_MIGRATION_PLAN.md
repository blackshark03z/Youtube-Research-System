# Phase 5 Migration Plan

Status: IMPLEMENTED

## Scope

- Migrate canonical `phase1_youtube_market_scanner_v1` into `research_system.discovery.market_scan`.
- Migrate canonical Competitor Dataset Tool v1.1.2 into `research_system.competitor_research.dataset`.
- Reuse Phase 4 Topic Scan and Video Probe as internal services.
- Preserve legacy entry points and output-oriented compatibility modes.
- Keep YT Input Collector, Topic Decision, Content Development, Production Handoff, Learning System, and YouTube Auto unchanged.

## Sequence

1. Verify Phase 4 commit/tag, clean tree, tests, secret scan, compile, and source checksums.
2. Capture legacy CLI/config/output contracts from canonical snapshots.
3. Migrate business policy behind Shared Core API, identity, storage, schema, and manifest services.
4. Add unified CLI and wrappers.
5. Compare canonical and migrated calculations on frozen offline fixtures.
6. Run fast/slow/security/integrity gates and prepare rollback evidence.

Rollback baseline: `phase4-topic-scan-video-probe-v0.2.0`.
