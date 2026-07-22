# Manual Opportunity Review Ledger V1

Status: implemented as a narrow operator-controlled review ledger.

The ledger records manual review events for existing persisted `NICHE_LEVEL` market candidates. It preserves source evidence separately and does not create opportunities, channels, topics, projects, Production Packages, rankings, or recommendations.

## Ownership And Schema

Ledger path:

`operator_reviews/opportunity_review_ledger.v1.json`

Schema identity:

- `schema_name`: `research-opportunity-review-ledger`
- `schema_version`: `1.0.0`

The file is owned by Research System runtime data. Source evidence remains in `market_candidates.json` and `topic_candidates.json`.

## Eligibility

Only records with all of the following are eligible:

- `opportunity_level: NICHE_LEVEL`
- `source_type: MARKET_CANDIDATE`
- persisted `market_candidate_id`
- `identity_status: PRESENT`

`TOPIC_LEVEL`, `UNKNOWN`, missing-identity, malformed, and unknown records cannot receive review events.

## Allowed States

- `PENDING_REVIEW`
- `SHORTLISTED`
- `ON_HOLD`
- `REJECTED`

`PENDING_REVIEW` is the projected state for an eligible opportunity with no events. It is not written automatically during reads.

`SHORTLISTED` means: selected for further evaluation, not approved for execution.

No `APPROVED`, `EXECUTE`, `CREATE_CHANNEL`, automatic selection, or bulk-review states exist.

## Append-Only History

Every valid transition appends one event. Existing events are validated, retained, and never edited or deleted by the ledger writer.

Each event records:

- server-generated `event_id`
- opportunity source type and persisted opportunity ID
- source reference
- previous and new state
- reason
- reviewer
- server-supplied timestamps
- source snapshot fingerprint
- optional notes

Every transition requires a non-empty reason and reviewer. Same-state writes fail with `NO_STATE_CHANGE`.

## Source Fingerprint Lineage

Each event stores a deterministic fingerprint of stable source opportunity fields at decision time. The fingerprint excludes filesystem mtimes, UI state, diagnostics, ledger state, and unordered serialization.

If source evidence changes after the latest event, the read model reports `SOURCE_EVIDENCE_CHANGED_SINCE_REVIEW`. Previous events are not rewritten.

## Concurrency And Failure Behavior

Writes use a narrow ledger lock file, reread the ledger under lock, verify `expected_previous_state`, append one event, validate the full ledger, and atomically replace the file.

Stale writes fail with `STALE_REVIEW_STATE`.

Malformed ledger files fail with `LEDGER_INVALID`. The system does not repair, truncate, or overwrite malformed ledger data.

## API

- `GET /api/v2/niche-opportunities/{safe_read_key}/review`
- `POST /api/v2/niche-opportunities/{safe_read_key}/review`

POST accepts only:

- `new_state`
- `reason`
- `reviewer`
- `expected_previous_state`
- optional `notes`

The server resolves opportunity identity, source reference, previous state, event ID, timestamps, and fingerprint.

## UI

The Profiles / Opportunities workspace shows current review state, latest reviewer/time/reason, source fingerprint, history, diagnostics, and a minimal manual review form for eligible `NICHE_LEVEL` records.

Ineligible records show diagnostics and no action form.

## Explicit Non-Goals

The ledger does not approve execution, create a channel, create a project, select a second niche, rank candidates, score candidates, run scans, call providers, or mutate source evidence.
