# Research System Product Scope V1

Status: DRAFT - product and architecture scope only.

This document defines the target Research System product boundary after the supported baseline. It does not change schemas, implementation, release compatibility, or the Production Package 1.0.0 contract.

The cross-system
[Research and Learning Data Roadmap](../../studio-control/docs/RESEARCH_LEARNING_DATA_ROADMAP.md)
is authoritative for the approved future data initiative. This Research-only
scope remains a supporting draft. Where the documents overlap, the cross-system
roadmap owns final data acquisition, usage-zone, export, and repository
boundaries.

## Product Goal

Research System is a generic, multi-channel YouTube research and content workflow system. It should help an operator discover opportunities, evaluate topics, run a versioned content workflow, approve stable research outputs, and export a validated Production Package that downstream systems can consume.

Mist of Ages is the first channel profile and first workflow profile. It is not the definition of the generic core.

This is a target product baseline, not a claim that every niche is already implemented.

## Target Operator

The target operator is a channel owner or content lead who wants repeatable research-to-package execution without editing code. The operator should be able to:

- create or select a channel;
- define channel policy and positioning;
- scan a niche or topic space;
- choose a topic candidate;
- run a pinned workflow profile version;
- review stage outputs and approve or reject candidates;
- export `content.md`, `publishing_package.md`, and `production_handoff.json`.

The operator keeps approval authority. The system may prepare candidates, summaries, scores, and package exports, but it must not silently approve, upload, publish, or create autonomous channels.

## Core Entities

| Entity | Intended meaning | Current evidence | Target state |
| --- | --- | --- | --- |
| `channel_id` / `channel_slug` | Stable channel workspace identity. | `src/research_system/content_development/legacy/channel_workspace.py:102`, `:175`, `:254` validate and create channel metadata. | Generic core identity. |
| `channel_profile` | Channel-specific audience, style, policy, hard gates, and constraints. | Existing channel metadata and learnings files are created by `channel_workspace.py:289` and `:299`; Mist prompt policy is embedded under `prompts/assets/workflows/mist_of_ages_assisted_content/`. | Versioned profile artifact outside generic code. |
| `niche_opportunity` | A scored opportunity found from search, competitor, or market signals. | Legacy scan commands exist in `youtube_topic_opportunity_scan.py:16` and `youtube_competitor_probe.py:17`. | First-class output with criteria, evidence, and operator review. |
| `topic_candidate` | Candidate topic approved or rejected before content work. | `src/research_system/topic_decision/service.py:87` to `:103` creates approved topic output. | Generic topic object linked to channel and workflow input. |
| `research_project` | Project workspace for one approved topic. | `src/research_system/content_development/legacy/channel_projects.py:401` and `:459` load/create channel projects. | Generic project lifecycle independent from one niche. |
| `workflow_profile_id` | Identifier for a workflow definition family. | Registry uses `workflow_id` in `prompts/assets/workflows/registry.json`. | Explicit workflow profile identity. |
| `workflow_version` | Immutable workflow version selected for a project. | `channel_workflow.py:187`, `:405`, `:422`, `:495` validate and resolve workflow versions. | Version-pinned for every workflow run. |
| `workflow_run_id` | One execution attempt of a workflow profile version. | Current workflow state has revisions and candidates, but no explicit run entity. | Add later as implementation slice after owner approval. |
| `package_id` | Approved package identity. | `channel_production_export.py:164` to `:220` checks package identity and stable files. | Preserve as package authority. |
| `package_version` | Immutable package version. | `production_package/service.py:60` to `:64` validates package identity. | Preserve Production Package 1.0.0 semantics. |

## Capabilities In Scope

- Multi-channel workspace management.
- Channel profile management.
- Niche and topic opportunity review.
- Versioned workflow profile registry.
- Prompt bundle and stage contract versioning.
- Operator approval and rejection of stage candidates.
- Resume-safe workflow state.
- Deterministic Production Package export.
- UI-first operation for non-developer usage.

## Channel-Specific Policy

Channel-specific policy belongs in `channel_profile` and `workflow_profile` artifacts, not generic Research System code.

Mist of Ages policy includes history niche positioning, 2D stick-figure visual constraints, cold-audience comprehension gates, 160px thumbnail readability checks, first-15-second proof, and package-authority rules. These are valid for the Mist profile, but they must not be assumed for future channels.

The generic core must not require every niche to use:

- history or Rome subject matter;
- stick-figure visual style;
- an Evidence Ledger when a later approved workflow uses a different evidence artifact;
- a 160px thumbnail gate when a later approved channel profile does not need it;
- one fixed model provider or model name.

## UI Journey

The intended UI journey is:

1. Channels.
2. Discover Niches.
3. Review Opportunities.
4. Topic Candidates.
5. Project.
6. Workflow.
7. Approval.
8. Export.

The current output boundary is Production Package `1.0.0`: `content.md`, `publishing_package.md`, and `production_handoff.json`.

## Out of Scope For This Draft

- No schema change.
- No Production Package contract change.
- No YouTube Auto change.
- No Learning integration design.
- No model/provider mandate.
- No second pilot niche selection.
- No auto-upload or publish automation.
- No autonomous channel creation.
- No migration or runtime conversion.
- No claim that draft contracts are implemented.

The second pilot niche remains an owner decision.
