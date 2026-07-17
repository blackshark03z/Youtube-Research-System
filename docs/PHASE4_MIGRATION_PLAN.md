# Phase 4 Migration Plan

Status: `COMPLETED`

## Gates

1. Preserve Phase 3 at commit `66d293fcf6c15e60fd72a334b1465e0a232ebdac` and tag `phase3-baseline-v0.1.0`.
2. Capture the two canonical CLI and output contracts before migration.
3. Move Topic Scan into `research_system.discovery.topic_scan` and Video Probe into `research_system.competitor_research.video_probe`.
4. Extend Shared Core only with deterministic API-key pooling and native-newline compatibility storage.
5. Keep root-level wrappers, with file and stdout parity plus deprecation text on stderr.
6. Validate every canonical record against frozen schema version `1.0.0`.
7. Prove legacy parity with frozen offline API responses and a frozen UTC anchor.
8. Run offline fast/slow suites, conditional live acceptance, secret scan, snapshot integrity check, commit, and tag.

## Scope Boundary

Phase 4 does not migrate full Market Scanner, Competitor Dataset Tool, YT Input Collector, Topic Decision, Content Development, Production Handoff, YouTube Auto, Production System, or Learning System.
