# Phase 5 Behavior Change Log

Business behavior changes: 0.

## Infrastructure and Representation Changes

| Change | Reason | Compatibility |
|---|---|---|
| Shared Core transport/key pool replaces component-local HTTP clients in unified mode | Single canonical infrastructure owner | wrapper keeps legacy inputs |
| Canonical JSON records and run manifests added | Phase 2 frozen schemas | legacy outputs remain available |
| Thumbnail URL is materialized as a portable `.url` reference when binary download is unavailable | Preserve video record and checksum without pretending download success | status is `REFERENCE_ONLY` |
| Resume checkpoint includes tool/schema/target/parameter identity | Prevent cross-run/workspace resume | mismatches fail explicitly |
| Topic Scan and Video Probe are invoked as internal services | Phase 4 reuse requirement | standalone commands unchanged |
| Shared Core `cache` and `secrets` source packages are explicitly unignored/tracked | Phase 4 clean-checkout rehearsal proved the broad ignore rules omitted required source | repairs packaging/rollback; runtime behavior unchanged |

No scoring, weighting, threshold, ranking, filtering, or rounding policy was optimized or redesigned.
