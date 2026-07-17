# Compatibility Status

Status: `PHASE 4 PARTIAL BUSINESS MIGRATION READY`

| Legacy surface | Target | Phase 3 status | Warning state |
|---|---|---|---|
| `youtube_topic_opportunity_scan.py` | Market Discovery / Topic Scan | Business logic migrated; exact output/stdout parity; canonical schema outputs | Enabled on stderr; no removal date |
| `youtube_competitor_probe.py` | Competitor Research / Video Probe | Business logic migrated; exact output/stdout parity; canonical schema outputs | Enabled on stderr; no removal date |
| Competitor Dataset manifest | Competitor Research schemas | Manifest import foundation ready; dataset workflow remains in source tool | Disabled |
| YT Input Collector `channel.json` / `project.json` | Content Development schemas | Project/reference adapter foundation ready; workspace model unchanged | Disabled |
| Current production ZIP manifest | `production_handoff` | Schema/policy ready; exporter adapter not wired into Collector | Disabled |

Unknown source fields are retained in `legacy_extra_fields`. Unknown legacy status values are retained and mapped conservatively. No old command emits a deprecation warning before Phase 4.

No full Market Scanner, Competitor Dataset workflow, channel workspace, or production export was copied into Shared Core. Topic Scan and Video Probe are `READY`; the rest remains `NOT_MIGRATED`.
