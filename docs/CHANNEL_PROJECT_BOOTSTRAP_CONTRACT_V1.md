# Channel Project Bootstrap Contract V1

## Purpose

`channel-project-bootstrap / 1.0.0` creates the minimum internal project workspace beneath an existing Channel Profile. It establishes project identity, immutable Channel Profile lineage, and an explicit pre-research state.

The operation is available through:

```text
POST /api/v2/channel-profiles/{channel_id}/projects
GET  /api/v2/channel-profiles/{channel_id}/projects
```

The POST body contains only:

```json
{
  "project_id": "contract_safe_identity",
  "display_title": "Owner-facing project title"
}
```

Clients cannot choose a path, timestamp, Channel Profile source, external identity, workflow, or execution state.

## Allowed Channel Profile States

Bootstrap accepts:

- `DRAFT_UNBOUND`, with no external YouTube identity;
- `BOUND`, whether represented by the lifecycle profile or the backward-compatible legacy channel projection.

The service resolves the Channel Profile server-side. A missing, invalid, unsupported, or concurrently changed profile fails closed. Bootstrap does not change the Channel Profile lifecycle.

## Identity And Workspace

`project_id` uses the canonical lowercase underscore identity syntax and is unique within:

```text
channels/{channel_slug}/projects/{project_id}
```

The only file created is:

```text
channel_project_bootstrap.json
```

No input, research, workflow, output, provider, job, credential, or production directories are created.

The manifest records:

- contract name and version;
- project identity and display title;
- canonical workspace location;
- `BOOTSTRAPPED` bootstrap state;
- immutable Channel Profile source reference and SHA-256 fingerprint;
- source profile projection, schema, lifecycle state, and update timestamp;
- external YouTube identity state as `ABSENT` or `BOUND`, without copying the identity or OAuth data;
- project workflow state as `NOT_BOUND`;
- source profile workflow state for operator visibility;
- research state as `NOT_STARTED`, with no start timestamp;
- service-authored creation and update timestamps.

Production style, OAuth references, credentials, browser profiles, publishing authorization, and provider configuration are not copied.

## Workflow And YouTube Deferral

External YouTube identity is not required. A `DRAFT_UNBOUND` profile can bootstrap a project while the external identity state remains `ABSENT`.

A project workflow is never selected during bootstrap. The project stores:

```json
{
  "status": "NOT_BOUND",
  "channel_profile_state": "DEFERRED",
  "binding": null
}
```

For lifecycle profiles, `channel_profile_state` reflects `DEFERRED` or `PINNED`. A pinned profile still does not bind the project. Legacy profiles use `LEGACY_UNSPECIFIED` so bootstrap does not invoke legacy default-workflow selection.

## Atomicity And Idempotency

Creation is serialized in-process and staged inside the canonical channel workspace. The staged manifest is written and validated before publication. The Channel Profile source fingerprint is checked again immediately before the staged directory is atomically renamed into the projects directory.

An identical retry returns the existing manifest without rewriting it. A changed title, changed Channel Profile lineage, an existing non-bootstrap project directory, or another identity collision returns a conflict. A failed write or publish removes the staged directory and any newly created empty projects directory; it leaves no project manifest or separate registry record.

The read model scans only `channel_project_bootstrap.json` files in canonical project directories, validates them, sorts by project identity, and never migrates or rewrites runtime files.

## Compatibility

This contract is layered beside:

- legacy `project.json` channel projects;
- package-bridge projects represented by `content_project_manifest.json`;
- the canonical content project state model that begins after approved topic and workflow inputs exist.

It does not change those schemas, states, loaders, or registry semantics. Existing Mist of Ages projects remain readable and are not migrated.

## Explicit Non-Goals

Bootstrap does not:

- run market or topic discovery;
- create or select topic candidates;
- collect evidence;
- call YouTube, Gemini, Flow, ElevenLabs, TTS, or another provider;
- create a research run, execution plan, workflow run, script, or Production Package;
- enqueue jobs or wake workers;
- bind a workflow implicitly;
- bind an external YouTube identity;
- approve policy or production style;
- authorize publishing.

## Boundary Before Research

`BOOTSTRAPPED` means only that an internal project identity and workspace exist. `research.status = NOT_STARTED` is authoritative.

Starting research requires a separate, future Research Execution Plan contract with explicit inputs, workflow and policy decisions, authorization, and its own state transition. Creating a bootstrap cannot satisfy or trigger that boundary.
