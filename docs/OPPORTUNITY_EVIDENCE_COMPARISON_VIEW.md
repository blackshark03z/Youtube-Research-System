# Opportunity Evidence Comparison View

Status: implemented as a read-only comparison surface.

The comparison view lets an operator compare existing persisted `NICHE_LEVEL` market candidates side by side. It does not decide, rank, shortlist, reject, approve, or create any opportunity.

## API

- `GET /api/v2/niche-opportunities/comparison`
- `GET /api/v2/niche-opportunities/comparison?candidate=<key1>&candidate=<key2>`

The route accepts repeated `candidate` query parameters. Candidate order is preserved. When no candidates are supplied, the view uses stable registry order when at least two persisted `NICHE_LEVEL` candidates exist.

Minimum candidates: 2

Maximum candidates: 4

## Eligibility

Only records with `opportunity_level: NICHE_LEVEL` are eligible comparison columns.

`TOPIC_LEVEL` records remain visible in the registry but are marked `NOT_ELIGIBLE_FOR_NICHE_COMPARISON` for this view. Unknown-level records are not promoted.

## Dimensions

The current read model compares only evidence already exposed by the registry:

- audience or target market;
- demand evidence;
- demand evidence artifact count;
- competition evidence;
- competitor count;
- trend or freshness evidence;
- production-fit evidence state;
- raw persisted scores, when present;
- validation state;
- channel binding;
- linked topic-candidate count;
- created and updated timestamps;
- channel/workflow policy context.

## Comparability Statuses

- `COMPARABLE`
- `PARTIALLY_COMPARABLE`
- `NOT_COMPARABLE`
- `MISSING`
- `NOT_PROVEN`
- `DIFFERENT_UNITS`
- `POLICY_CONTEXT_ONLY`

Missing optional fields use the approved states `NOT_CONFIGURED`, `NOT_AVAILABLE`, and `NOT_PROVEN`. Malformed evidence returns diagnostics and is not repaired.

## No Score Or Winner

The comparison view never calculates aggregate scores, weighted averages, normalized 0-100 values, rankings, or winners. If a persisted source score exists, the view displays the raw value and marks scale or methodology as `NOT_PROVEN` when absent. Scores are not combined with unrelated evidence.

## Policy Boundary

Mist-specific context may appear only as `CHANNEL_OR_WORKFLOW_POLICY_CONTEXT`. It does not influence generic comparison ranking and is not generic core policy.

## Read-Only Guarantees

Repeated comparison requests and UI actions do not create files, rewrite source evidence, alter source timestamps, create review decisions, create projects or channels, change candidate status, write shared runtime, start jobs, or call external APIs.

## Current Limitations

- No persisted comparison record exists; `comparison_id` is always `NOT_PERSISTED`.
- No opportunity review ledger exists yet.
- No lifecycle action exists for approving, rejecting, shortlisting, or creating channels/projects.
- No second niche has been selected.
