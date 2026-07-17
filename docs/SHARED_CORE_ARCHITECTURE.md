# Shared Core Architecture

Status: `PHASE 3 IMPLEMENTED`

## Boundary

Shared Core supplies channel-neutral infrastructure to the five business modules. It has no baseline, outlier, opportunity score, topic gate, content strategy, narration, package, or production strategy.

## Capability Map

| Capability | Package | Contract |
|---|---|---|
| Configuration | `shared.config` | Immutable config; explicit > environment > JSON file > default; legacy API key file is opt-in. |
| Secret safety | `shared.secrets` | Alias detection, recursive redaction, artifact rejection, URL query redaction. |
| YouTube API | `shared.youtube_api` | Encoded request construction, timeout, JSON/API/HTTP normalization, injectable transport. |
| Retry/quota | `shared.retry` | Bounded exponential backoff, retry classification, injected sleeper, final-cause preservation. |
| Pagination | `shared.pagination` | Page token iteration, item/page limits, duplicate protection, diagnostics. |
| Parsing/time | `shared.parsing`, `shared.time` | Duration, datetime, safe integer, video ID, UTC/frozen clock, age calculation. |
| Paths/identity | `shared.paths`, `shared.identity` | Portable relative paths, traversal prevention, stable/deterministic/generated IDs. |
| Schemas | `shared.schemas` | Registry lookup by name/version, checksum, catalog integrity, Draft 2020-12 validation. |
| Policy validation | `shared.validation` | Baseline/outlier, operator verdict, approved package, handoff identity/file/checksum invariants. |
| Serialization/storage | `shared.serialization`, `shared.storage` | Deterministic UTF-8 JSON, atomic JSON/text/CSV, optional fsync, checksum, stale-temp recovery. |
| Cache | `shared.cache` | Deterministic key, namespace, TTL, schema/tool metadata, hit/miss/corruption/disabled states. |
| Manifests | `shared.manifests` | Research run and artifact-index helpers with secret rejection. |
| Logging | `shared.logging` | Local logger factory, text/JSONL formatting, context fields, secret and URL redaction. |
| Compatibility | `shared.compatibility` | Adapter protocol, import result, extra-field retention, command mapping, disabled warnings. |

## Dependency Direction

```text
Business modules -> Shared Core -> Python standard library + jsonschema
```

Shared Core does not import a business module. Business boundary packages are importable placeholders and report `NOT_MIGRATED` through `python -m research_system status`.

## State Rules

- JSON machine artifacts are canonical.
- Markdown is review/content material.
- CSV is tabular export.
- Cache is disposable and never canonical.
- Portable artifacts do not store absolute paths or secrets.
- Time, transport, and sleeper behavior is injectable for deterministic offline tests.

## Failure Boundaries

- Configuration raises `ConfigError`.
- Transport/retry raises categorized `ApiError` with final cause and attempt.
- Schema and policy failures return explicit error lists.
- Cache corruption becomes a diagnosed miss; it does not overwrite canonical state.
- Atomic writes replace the destination only after a complete temporary write.
- Production handoff validation fails closed on missing or mismatched files.

