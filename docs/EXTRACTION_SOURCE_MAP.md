# Extraction Source Map

## Phase 6 Canonical Root

- YT Input Collector R4A3C:
  `../canonical_audit_20260717_1918/research_system_sources/extracted_components/YT_input_collector_source_snapshot_2026-07-17/YT input collector`
- ZIP SHA-256:
  `BF805F38E801AD250B89E0842883FD15B3A72CF47F9B247BE216F993D2D8BE5D`
- Source commit:
  `58c67aba1574b1bb74902bfca5aba85bb9a56dd0c`

This root came only from the attached canonical outer bundle. The snapshot remained read-only.

## Phase 5 Canonical Roots

- Market Scanner:
  `../canonical_audit_20260717_1918/research_system_sources/extracted_components/phase1_youtube_market_scanner_v1-source-snapshot-20260717-185441/phase1_youtube_market_scanner_v1`
- Competitor Dataset Tool v1.1.2:
  `../canonical_audit_20260717_1918/research_system_sources/extracted_components/source_snapshot_v1.1.2`

Both roots came from the attached canonical outer bundle and remained read-only. No ZIP from Downloads, prior `work/`, or prior `outputs/` was used as canonical source.

Status: `PHASE 3 PROVENANCE`

Canonical snapshots were read-only. No source file below was modified.

## Capability Provenance

| Capability | Canonical donor and version | Exact source behavior | Retained | Intentionally changed | Proof |
|---|---|---|---|---|---|
| Config | Competitor Dataset v1.1.2 `config/loader.py`: `_load_yaml`, `_env_overrides`, `load_settings`; Collector `youtube_research_core.py`: `load_api_key` | Layered config and env/API-key compatibility | Explicit overrides, env, file, defaults; legacy key file path | Foundation config file is JSON for dependency-neutral core; immutable dataclass; explicit precedence fixed | `test_config_precedence`, API key tests |
| Secret/logging | Competitor Dataset v1.1.2 `logging_config.py`: `mask_secret`, `sanitize_for_logging`, `sanitize_message`, `SecretSanitizerFilter` | Redact secrets before output | Recursive redaction and logging filter | Expanded normalized alias set; query URL key redaction; artifact rejection | secret and logging tests, release scan |
| YouTube client | Competitor Dataset v1.1.2 `clients/youtube_client.py`: `YouTubeClient.get`, `_build_url`, `_classify_http_error`, `_extract_api_error`; Collector R4A3C `youtube_research_core.py`: `YouTubeResearchClient.get` | urllib transport, timeout, encoded query, HTTP/API errors, request counts | Error categories, bounded attempts, injectable fetch behavior | Transport interface is a simple callable; API key pool rotation deferred; no business logic | API normalization/retry tests |
| Retry/quota | Competitor Dataset v1.1.2 `YouTubeClient.get`, `clients/api_key_pool.py`: `ApiKeyPool.handle_error`; Collector `YouTubeResearchClient.get` | Transient HTTP retry and exponential backoff | 429/5xx/network retry; quota/invalid key non-retry | Retry policy separated; sleeper injected; attempts are explicit; key rotation deferred to compatibility migration | retry/exhaustion/sleeper tests |
| Pagination | Competitor Dataset v1.1.2 `services/channel_collector.py`: `collect_recent_longform`; Market Scanner V1 `YouTubeApi.list_upload_video_ids` | `nextPageToken`, limits, empty termination | Page-token iteration and max limit | Generic fetch callback, duplicate protection, max-page stop, diagnostics | pagination tests |
| Parsing | Competitor Dataset v1.1.2 `utils/common.py`: `parse_datetime`, `parse_iso8601_duration`, `format_duration`, `safe_int`; Scanner V1 equivalents; Collector equivalents | ISO duration, UTC datetime, safe integer | Strict parsing and formatting behavior | Malformed duration now raises explicit error; generic video ID extraction added | parser tests |
| Time | Collector R4A3C `youtube_research_core.py`: `utc_now`, `utc_now_iso`, `parse_scan_anchor_at`, `resolve_scan_anchor_at` | UTC anchors and injectable now function | Timezone-aware UTC output and frozen time | Dedicated `UtcClock`; direct business-module `now` calls are unnecessary | time tests |
| Paths | Collector R4A3C `channel_workspace.py`: `validate_channel_slug`, `ensure_descendant`, `canonical_channel_paths` | Descendant guard and channel-safe paths | Traversal prevention and explicit root resolution | Generic portable relative-path layer; no channel business model in Shared Core | Windows/POSIX/traversal tests |
| Identity | Collector channel/project stable slug behavior; Phase 2 stable ID contract | Stable channel/project identities independent of absolute path | Existing IDs are never rewritten | Added namespace-safe deterministic import/run/project helpers | identity tests |
| Schemas | Accepted Phase 2 `outputs/schemas/*.schema.json` version 1.0.0 | 23 frozen Draft 2020-12 contracts | Files copied byte-identically | Only repository path and registry catalog added | source/destination checksums; registry tests |
| Policy | Phase 2 `schema_tools/validator.py`, `policies.py`; Collector `channel_production_export.py`: `_stable_artifact_entry`, `_build_summary` | Baseline/outlier and handoff identity/hash invariants | Fail-closed validation and immutable decisions/packages | Registry passed explicitly; no content workflow logic copied | policy/handoff tests |
| Serialization | Collector `youtube_research_core.py`: `stable_json_dumps`; Phase 2 deterministic serializer | Stable JSON and SHA-256 | Sorted UTF-8 JSON, no NaN | Canonical newline fixed | serialization tests |
| Storage | Competitor Dataset v1.1.2 `utils/io.py`: `write_csv`, `write_json_atomic`; Collector `channel_workspace.py` `_write_json_atomic`; `channel_workflow_write.py`: `_write_bytes_atomic`, `_write_json_atomic`, `_write_staged_file` | Parent creation, temp write, flush/fsync, replace | Atomic replacement and optional fsync | Generic stale-temp cleanup is explicit; full Collector transaction engine is not copied | fast atomic tests; slow fsync/recovery tests |
| Cache | Collector R4A3C `youtube_research_core.py`: `build_request_fingerprint`, `YouTubeResearchClient._cache_path/get`, `RequestStats` | Deterministic request cache and hit count | Deterministic key and diagnostics | Generic namespace, TTL, schema/tool context, corruption/disabled states | cache tests |
| Manifests | Competitor Dataset v1.1.2 `exporters/manifest_exporter.py`: `write_manifest`; Collector Topic Scan run manifest; Phase 2 schema | Run metadata, output refs, warnings and request/cache context | Versioned run/artifact metadata | Shared helper rejects secret fields before serialization | manifest tests |
| Compatibility | Accepted Phase 2 `LEGACY_SCHEMA_MAPPING.md`, `schema_tools/legacy_adapters.py` | Legacy extra-field preservation | Unknown data retained | Added adapter protocol/result and command registry; warnings remain disabled | compatibility tests |

## Conflicts Resolved Explicitly

- Config formats differed. Shared Core uses JSON while wrappers may continue parsing their old CSV/YAML inputs before passing explicit values.
- Retry counts were expressed differently. Shared Core defines `max_attempts` as total attempts, not retries after the first request.
- Duration parsers varied in malformed-input behavior. Shared Core rejects malformed input instead of returning zero.
- Atomic storage donors ranged from simple replacement to a full workflow transaction engine. Shared Core retains atomic replacement and optional fsync, while the Collector transaction/recovery workflow remains owned by Content Development.
- API key rotation existed only in the Competitor Dataset donor during Phase 3. Phase 4 adds a bounded Shared Core pool around the unchanged single-key client; business modules do not implement their own rotation.

## Phase 4 Business Extraction

| Canonical path and function | Source behavior retained | Target | Proof |
|---|---|---|---|
| `standalone_scripts/youtube_topic_opportunity_scan.py`: `main` | Multi-query search, date/min-duration filters, first-seen dedupe, baseline assembly, ranking and files | `discovery/topic_scan/service.py`: `collect_topic_rows`, output adapters | exact Topic parity test |
| Same: `batch_videos`, `batch_channels`, `recent_upload_ids` | Batch size/order and single-page upload request | Topic service private API helpers using injected Shared client | parity and edge tests |
| Same: `video_format`, score block | `<180` SHORT rule, same-format median, outlier, VPD, views/subscriber, score weights and rounding | Topic service only; not Shared Core | exact Topic parity test |
| `standalone_scripts/youtube_competitor_probe.py`: `extract_video_id` | Raw/watch/short/embed/live ID forms | `video_probe/service.py`: `extract_video_id` | URL/invalid tests and parity |
| Same: `find_video_by_query`, `get_*` | First relevance result, target/channel/uploads fetch, upload order | Probe service with injected Shared client | parity test |
| Same: `normalize_video`, baseline block | Age, duration, VPD, target exclusion, all-upload median and outlier | Probe service only | exact Probe parity test |
| Both: `load_api_key`, `api_get` | Compatible inputs and API request semantics | Shared `key_pool.py`, `client.py`, config/retry | key-pool and client tests |
| Both: file writes | Legacy BOM/newline/name/order; canonical atomic output | Shared atomic storage plus business exporters | byte parity and storage tests |

Intentional business changes: none. New canonical adapters add schema records/manifests without altering compatibility behavior.
