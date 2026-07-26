# Compatibility Status

This document is a historical Research phase snapshot. Its Phase 6 statement
that Learning System was `NOT_IMPLEMENTED` describes that release boundary, not
the current Learning 0.1.0 repository. Current cross-system status is governed
by the Studio Control
[Release Compatibility Matrix](../../studio-control/RELEASE_COMPATIBILITY_MATRIX.md);
the approved future data initiative is governed by the
[Research and Learning Data Roadmap](../../studio-control/docs/RESEARCH_LEARNING_DATA_ROADMAP.md).

## Phase 6

| Surface | Canonical status | Legacy status | Proof |
|---|---|---|---|
| Topic Decision | READY | new canonical boundary | frozen-schema and verdict tests |
| Channel workspace/project | READY | R4A3C READY | source/output parity and reopen tests |
| Prompt bundle/parser | READY | R4A3C READY | byte checksums and parser fixtures |
| Content Development | READY | R4A3C workflow retained | offline end-to-end |
| Production Handoff | READY | legacy ZIP retained | exact three-file export |
| `scripts/ui_server.py` | compatibility only | READY | stderr-only warning |

Existing Phase 4 and Phase 5 commands are unchanged. Unknown legacy fields remain in `legacy_extra_fields`. YouTube Auto is `EXTERNAL_UNCHANGED` and Learning System is `NOT_IMPLEMENTED`.

## Phase 5

| Component | Unified CLI | Legacy wrapper | Canonical schema | Offline parity |
|---|---|---|---|---|
| Market Scanner | READY | READY | PASS | PASS |
| Competitor Dataset v1.1.2 | READY | READY | PASS | PASS |
| Topic Scan | READY | READY | PASS | unchanged |
| Video Probe | READY | READY | PASS | unchanged |

Wrapper warnings are stderr-only. Unified mode uses Shared Core key pool and infrastructure. Legacy mode preserves output-oriented contracts. Live API acceptance remains conditional on runtime credentials.

Status: `PHASE 4 PARTIAL BUSINESS MIGRATION READY`

| Legacy surface | Target | Phase 3 status | Warning state |
|---|---|---|---|
| `youtube_topic_opportunity_scan.py` | Market Discovery / Topic Scan | Business logic migrated; exact output/stdout parity; canonical schema outputs | Enabled on stderr; no removal date |
| `youtube_competitor_probe.py` | Competitor Research / Video Probe | Business logic migrated; exact output/stdout parity; canonical schema outputs | Enabled on stderr; no removal date |
| Competitor Dataset manifest | Competitor Research schemas | Manifest import foundation ready; dataset workflow remains in source tool | Disabled |
| YT Input Collector `channel.json` / `project.json` | Content Development schemas | Project/reference adapter foundation ready; workspace model unchanged | Disabled |
| Current production ZIP manifest | `production_handoff` | Schema/policy ready; exporter adapter not wired into Collector | Disabled |

Unknown source fields are retained in `legacy_extra_fields`. Unknown legacy status values are retained and mapped conservatively. No old command emits a deprecation warning before Phase 4.

No business workflow was copied into Shared Core. All internal Research System modules are now `READY`; compatibility engines remain owned by their business modules.
