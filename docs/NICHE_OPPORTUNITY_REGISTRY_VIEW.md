# Niche Opportunity Registry View

Status: implemented as a read-only evidence registry.

The registry view exposes existing discovery evidence without starting scans, calling providers, changing candidate state, or creating projects.

## API

- `GET /api/v2/niche-opportunities`
- `GET /api/v2/niche-opportunities/{safe_read_key}`

Supported optional filters:

- `channel_id`
- `opportunity_level`
- `source_type`
- `validation_state`

The only accepted detail key is an already-persisted candidate identity, currently `market_candidate_id` or `topic_candidate_id`. If the persisted identity is absent, the record reports `identity_status: MISSING` and does not invent an ID.

## Source Contract

| Source | Registry classification | Opportunity level |
| --- | --- | --- |
| `market_candidates.json` | `CANONICAL_STRUCTURED_SOURCE` | `NICHE_LEVEL` |
| `topic_candidates.json` | `TOPIC_LEVEL_NOT_NICHE_LEVEL` | `TOPIC_LEVEL` |

Topic candidates can support traceability, but they are not relabeled as niche opportunities.

## Read-Only Boundary

The response always reports:

- `read_only: true`
- `write_actions: []`

The view does not add, edit, save, delete, activate, migrate, scan, refresh from YouTube, create, approve, reject, export, or start production.

## Mist Policy Boundary

Mist-specific context in this view is tagged as either `CHANNEL_POLICY` or `WORKFLOW_POLICY`. It is not generic core policy and must not be treated as required for future channels or niches.
