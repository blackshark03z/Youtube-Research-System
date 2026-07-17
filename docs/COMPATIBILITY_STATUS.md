# Compatibility Status

Status: `FOUNDATION READY; BUSINESS MIGRATION NOT STARTED`

| Legacy surface | Target | Phase 3 status | Warning state |
|---|---|---|---|
| `youtube_topic_opportunity_scan.py` | Market Discovery | Import adapter and command mapping foundation ready; business implementation not migrated | Disabled |
| `youtube_competitor_probe.py` | Competitor Research | Probe import adapter and command mapping foundation ready; business implementation not migrated | Disabled |
| Competitor Dataset manifest | Competitor Research schemas | Manifest import foundation ready; dataset workflow remains in source tool | Disabled |
| YT Input Collector `channel.json` / `project.json` | Content Development schemas | Project/reference adapter foundation ready; workspace model unchanged | Disabled |
| Current production ZIP manifest | `production_handoff` | Schema/policy ready; exporter adapter not wired into Collector | Disabled |

Unknown source fields are retained in `legacy_extra_fields`. Unknown legacy status values are retained and mapped conservatively. No old command emits a deprecation warning before Phase 4.

No full business workflow, channel workspace, or production export was copied into Shared Core.

