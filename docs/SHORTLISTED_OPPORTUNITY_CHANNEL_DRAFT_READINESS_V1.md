# Shortlisted Opportunity Channel Draft Readiness V1

Status: implemented as a deterministic read-only preview.

This slice turns an existing `SHORTLISTED` `NICHE_LEVEL` market candidate into a Channel Profile draft preview and readiness assessment. It helps the operator inspect what a future Channel Profile could contain, where each value came from, what is missing, and which values still require an owner decision.

It does not create a channel, persist a draft, allocate a `channel_id`, create a project, bind a workflow, select a second niche, run scans, call providers, or modify source evidence.

## API

`GET /api/v2/niche-opportunities/{safe_read_key}/channel-draft`

The route returns:

- eligibility and draft status;
- source opportunity identity and fingerprint;
- latest review lineage;
- proposed Channel Profile fields;
- field provenance for every proposed field;
- missing required fields;
- owner-decision fields;
- policy-context fields;
- blockers and warnings;
- deterministic draft fingerprint;
- Channel Profile contract reference;
- no write actions.

This preview route remains GET-only. A separate owner-authorized lifecycle contract may consume its exact opportunity, review, source-fingerprint, and draft-fingerprint lineage through `POST /api/v2/channel-profiles`; the preview itself still performs no write.

## Eligibility

The preview is eligible only when all conditions are true:

- the opportunity exists;
- `opportunity_level` is `NICHE_LEVEL`;
- `source_type` is `MARKET_CANDIDATE`;
- persisted `market_candidate_id` is present through `safe_read_key`;
- source evidence is not invalid;
- review ledger is valid;
- projected review state is `SHORTLISTED`;
- latest review event exists;
- Channel Profile contract is readable.

Explicit ineligible diagnostics include:

- `OPPORTUNITY_NOT_FOUND`
- `SOURCE_INVALID`
- `NOT_NICHE_LEVEL`
- `IDENTITY_MISSING`
- `LEDGER_INVALID`
- `NOT_SHORTLISTED`
- `REVIEW_EVENT_MISSING`
- `PROFILE_CONTRACT_UNAVAILABLE`

`SHORTLISTED` means selected for further evaluation, not approved for channel creation.

## Draft Model

The draft identity is always:

`NOT_PERSISTED`

The preview includes:

- `source_opportunity`: source key, source type, opportunity ID, label, source ref, source fingerprint, identity status, and opportunity level;
- `review_lineage`: projected state, latest review event ID, reviewer, reason, review time, review fingerprint, current evidence fingerprint, and evidence-change flag;
- `proposed_channel_profile`: fields supported by the existing Channel Profile registry contract;
- `field_provenance`: one provenance record per proposed field;
- `readiness`: overall state, required fields, missing fields, owner-decision fields, policy-context fields, blockers, and warnings;
- `draft_fingerprint`: deterministic hash over stable source evidence, latest review lineage, profile contract reference, proposed fields, and provenance.

The fingerprint excludes request time, filesystem mtimes, UI state, unordered serialization, and generated draft IDs.

## Provenance Types

Allowed provenance types are:

- `SOURCE_EVIDENCE`
- `REVIEW_DECISION`
- `CHANNEL_POLICY`
- `WORKFLOW_POLICY`
- `EXISTING_PROFILE_DEFAULT`
- `OWNER_DECISION_REQUIRED`
- `NOT_AVAILABLE`
- `NOT_PROVEN`

Candidate labels and audience evidence may appear as proposals, but final channel identity, display name, handle, audience wording, workflow binding, and permission to create a channel remain owner decisions.

Existing defaults are marked `EXISTING_PROFILE_DEFAULT`. Mist-specific policy stays `CHANNEL_POLICY` or `WORKFLOW_POLICY` and is not promoted into generic channel requirements.

## Readiness States

Allowed readiness states are:

- `INELIGIBLE`
- `INCOMPLETE`
- `READY_FOR_OWNER_REVIEW`

`READY_FOR_OWNER_REVIEW` means the read-only draft is complete enough for the owner to review. It does not mean approved, executable, or automatically creatable. The provisional lifecycle service requires a separate explicit owner decision and revalidates all lineage before creating an internal `DRAFT_UNBOUND` profile.

## Missing Fields And Owner Decisions

Missing required fields are blockers and produce `INCOMPLETE`.

Owner-decision fields are explicit and do not imply automatic creation. They include final channel ID/slug, display name, YouTube binding, audience wording, content format, niche cluster, workflow binding, and approval to create a Channel Profile.

## Evidence Changed Since Review

If the current source fingerprint differs from the latest review event fingerprint, the preview reports `SOURCE_EVIDENCE_CHANGED_SINCE_REVIEW`, shows both fingerprints, and adds a warning.

The review state remains `SHORTLISTED`, and the ledger is not rewritten.

## Contract Relationship

The preview uses the existing read-only Channel Profile registry view as the profile contract reference:

- name: `channel-profile-registry-view`
- version: `1.0.0`
- path: `src/research_system/content_development/legacy/channel_profile_registry.py`
- symbol: `build_channel_profile_registry_view`

Workflow Profile selection remains a separately versioned contract. The preview does not silently choose the latest workflow, a default workflow, Mist of Ages, a production style, or a YouTube Auto style version.

The write boundary is documented in `PROVISIONAL_CHANNEL_PROFILE_LIFECYCLE_V1.md`. It creates internal identity without changing this read-only draft contract and binds YouTube identity only through a later separate operation.

## Read-Only Guarantees

Repeated GET requests do not:

- create files or directories;
- create review events;
- persist draft JSON;
- create Channel Profile files;
- allocate a `channel_id`;
- mutate source evidence;
- modify workflow bindings;
- create projects or topics;
- launch scans;
- call providers;
- modify Production Package artifacts.

## Explicit Non-Goals

This preview milestone does not itself implement profile persistence, project creation, workflow binding, execution approval, ranking, scoring, auto-selection, provider refresh, YouTube refresh, Production Package changes, compatibility matrix changes, or second-niche selection. Provisional persistence is owned by the separate lifecycle V1 contract.
