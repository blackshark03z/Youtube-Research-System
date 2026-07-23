# Research Execution Plan Contract V1

## Purpose

`research-execution-plan / 1.0.0` is the plan-only boundary between a Channel Project Bootstrap and any future research execution operation.

Creating a plan records proposed stages, dependencies, readiness diagnostics, immutable lineage, and an explicit operator planning request. It does not authorize or start research.

The API surface is:

```text
POST /api/v2/channel-profiles/{channel_id}/projects/{project_id}/research-plan
GET  /api/v2/channel-profiles/{channel_id}/projects/{project_id}/research-plan
```

## Planning Versus Execution

A successful plan has:

```text
plan_state: PLAN_CREATED
execution_authorization.status: NOT_AUTHORIZED
research.status: NOT_STARTED
readiness.status: NOT_READY
```

`PLAN_CREATED` is not a project lifecycle transition. It does not create a canonical content project manifest or move the project into `CREATED`, `INPUTS_READY`, or `RESEARCHING`.

The proposed stages reuse existing Content Project terminology:

1. `INPUTS_READY`
2. `RESEARCHING`
3. `PACKAGE_REVIEW`

They are planning records only. Every stage remains `PROPOSED`.

## Allowed Project Preconditions

The service resolves the Channel Profile and bootstrap server-side. The project must:

- be present beneath the canonical channel workspace;
- contain a valid `channel-project-bootstrap / 1.0.0` manifest;
- have `bootstrap_state = BOOTSTRAPPED`;
- have `research.status = NOT_STARTED`;
- match the requested channel and project identities.

Missing, malformed, or lifecycle-ineligible projects fail closed.

## Planning Request

The command accepts only:

```json
{
  "planning_request": {
    "decision": "CREATE_RESEARCH_EXECUTION_PLAN",
    "requested_by": "Owner or operator identity",
    "request_reference": "Stable planning request reference"
  },
  "research_objective": "Optional approved objective",
  "workflow_binding": null,
  "expected_bootstrap_sha256": "64-character SHA-256"
}
```

`research_objective` and `workflow_binding` are optional. Paths, timestamps, lifecycle state, execution authorization, provider configuration, and output locations are server-owned.

## Lineage And Stale-Write Protection

The persisted plan contains:

- the immutable Channel Profile lineage copied from the bootstrap;
- bootstrap schema and project identity;
- portable bootstrap manifest reference;
- bootstrap manifest SHA-256;
- bootstrap creation timestamp;
- project display title and canonical identities.

The caller must provide `expected_bootstrap_sha256`. The service compares it before planning and checks the bootstrap bytes again immediately before publishing the plan. A mismatch returns `STALE_PROJECT_BOOTSTRAP`.

The bootstrap manifest is never rewritten.

## Workflow-Deferred Behavior

Planning succeeds when the project workflow is `NOT_BOUND`.

When no workflow is supplied, the plan records:

```json
{
  "status": "NOT_BOUND",
  "source": "PROJECT_BOOTSTRAP",
  "binding": null,
  "project_state_unchanged": true
}
```

Readiness includes `WORKFLOW_BINDING_REQUIRED`. The service does not query or select the latest, default, Mist of Ages, or legacy synthesized workflow.

An explicitly supplied workflow must include profile ID, version, and definition SHA-256. The service validates that exact version and digest against the workflow registry. It is stored as `PROPOSED_BINDING`, not applied to the project, and readiness includes `WORKFLOW_BINDING_NOT_APPLIED`.

Model assignments and production style are outside this contract.

## Dependencies And Readiness

The plan records these dependencies:

- `PROJECT_BOOTSTRAP`;
- `RESEARCH_OBJECTIVE_APPROVED`;
- `PROJECT_WORKFLOW_BOUND`;
- `EXTERNAL_YOUTUBE_IDENTITY`;
- `EXECUTION_AUTHORIZED`.

External YouTube identity is not required for planning. Its state is retained as `ABSENT` or `BOUND` without copying external identity values, OAuth references, credentials, or publishing authorization.

Execution readiness is always false in V1. At minimum, `EXECUTION_AUTHORIZATION_REQUIRED` remains a blocker. A missing objective or workflow adds its own blocker. Diagnostics explicitly confirm that research remains `NOT_STARTED`.

## Determinism, Idempotency, And Atomicity

`plan_fingerprint` is SHA-256 over canonical JSON planning material. Authoritative creation and update timestamps are excluded, so the same inputs and lineage produce the same fingerprint.

An identical retry returns the existing plan without rewriting bytes, timestamps, or filesystem mtime. Different planning material returns `RESEARCH_PLAN_CONFLICT`.

Creation writes and validates a staged file in the canonical project directory, rechecks bootstrap bytes, and atomically replaces the final plan path. A failed validation or publish removes the staged file and leaves no partial plan.

GET and registry reads validate the plan and never migrate or rewrite it.

## Execution Authorization Boundary

The plan always persists:

```json
{
  "status": "NOT_AUTHORIZED",
  "authorized_at": null,
  "authorization_reference": null
}
```

No field in the planning request can override this value. A future execution contract must define its own authorization, state transition, worker behavior, and failure recovery. It must not infer authorization from plan presence.

## Explicit Non-Goals

This contract does not:

- start research or change project research state;
- bind a workflow to the project;
- run market, topic, competitor, or evidence scans;
- create or approve a topic;
- call a model, provider, browser, or external service;
- enqueue jobs or wake workers;
- create scripts, research outputs, packages, or production artifacts;
- select model assignments, production style, language, geography, or publishing policy;
- modify existing Mist of Ages projects or Production Package contracts.
