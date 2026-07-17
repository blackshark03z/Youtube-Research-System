# Legacy Config Mapping: Phase 5

| Legacy key/input | Unified target | Conversion | Default | Status |
|---|---|---|---|---|
| Market `queries_file` | `MarketScanOptions.queries` | CSV/text to `QuerySpec` | local query file | supported |
| Market key file | Shared Core key pool | non-empty lines/explicit key | local key file | wrapper only |
| `collection.videos_per_channel` | `DatasetOptions.videos_per_channel` | integer | 30 | supported |
| `collection.min_duration_seconds` | `DatasetOptions.min_duration_seconds` | integer | 300 | supported |
| `collection.max_duration_seconds` | `DatasetOptions.max_duration_seconds` | integer/null | null | supported |
| `collection.max_uploads_scanned_per_channel` | `DatasetOptions.max_uploads_scanned_per_channel` | integer | 500 | supported |
| `collection.min_baseline_age_days` | `DatasetOptions.min_baseline_age_days` | float | 7 | supported |
| `thumbnails.enabled` | `download_thumbnails` | boolean | true | supported |
| `transcripts.enabled` | `download_transcripts` | boolean | false | supported |
| `project.output_dir` | `--output-dir` | path | command-specific | supported |
| legacy YAML document | wrapper adapter | selected keys only | none | deprecated |

Ambiguous or unknown legacy YAML keys are not silently promoted into canonical Research System state. Shared Core JSON/env configuration remains authoritative for transport, retry, cache, and key-pool infrastructure.
