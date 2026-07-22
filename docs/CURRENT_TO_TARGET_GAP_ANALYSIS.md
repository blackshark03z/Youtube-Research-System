# Current To Target Gap Analysis

Status: DRAFT - evidence-based documentation only.

This analysis compares the current Research System implementation with the target generic product scope and workflow profile architecture. No source files, schemas, manifests, compatibility matrix entries, or downstream systems were changed by this task.

## Summary

Research System already has important generic building blocks: channel workspaces, read-only channel profile visibility, project lifecycle, workflow registry/version binding, a read-only workflow profile registry view, read-only niche/topic evidence visibility, candidate approval/rejection, stable artifact export, and Production Package validation. These claims are based on source evidence listed below, not on draft documentation alone. The major gap is product architecture durability: Mist of Ages policy, model mapping, review lifecycle, and runtime defaults are still mixed with generic mechanisms in ways that make the first profile work but do not yet form a clean multi-niche product surface. The read-only registry views do not mean the full multi-channel or niche-opportunity product is complete.

## Hard-Coded Area Classification

| Area | Classification | Evidence | Notes |
| --- | --- | --- | --- |
| `mist_of_ages` runtime defaults | CONFIGURABLE_BUT_HARDCODED | `scripts/ui_server.py:66`, `:71`; `src/research_system/content_development/legacy/ui_server.py:26` | Launcher and legacy UI default to Mist paths. |
| Mist workflow registry default | CONFIGURABLE_BUT_HARDCODED | `prompts/assets/workflows/registry.json` maps `mist_of_ages` to `mist_of_ages_assisted_content`. | Useful first profile, but not a generic multi-profile registry UX yet. |
| Mist/history/stick-figure policy | REQUIRED_CHANNEL_POLICY | `mist_of_ages_assisted_content/v3/prompts/prompt_01_transcript_analyst.md:5`, `prompt_05_main_writer.md:5`, `prompt_04_retention_architect.md:52` | Belongs in Mist channel/workflow profile, not generic core. |
| Stage 0 demand gates and 160px checks | REQUIRED_CHANNEL_POLICY | `v3/contracts/premise_gate_contract.json:6`, `:96`; `v3/prompts/prompt_03_creative_strategist.md:102` | Strong Mist policy, should remain profile-scoped. |
| Fixed model names | CONFIGURABLE_BUT_HARDCODED | `v3/workflow.json:156`, `:175`, `:199`, `:222`, `:243`, `:261`, `:286`, `:306` | Should become model execution profiles. |
| Legacy command outputs | LEGACY_ONLY | `youtube_topic_opportunity_scan.py:22`; `youtube_competitor_probe.py:21` | Useful scan entry points, but not first-class UI/product entities. |
| Channel/project/workflow identity fields | GENERIC_CORE | `channel_workspace.py:102`; `channel_projects.py:157`; `channel_workflow.py:187`; `channel_workflow.py:495` | These are reusable generic foundations. |
| Production Package files | GENERIC_CORE | `production_handoff/exporters.py:12`; `production_handoff/service.py:51`; `production_package/service.py:15` | Preserve supported package contract. |

## Capability Gap Table

| Capability | Current implementation | Evidence path/symbol | Target | Gap | Risk | Smallest next task |
| --- | --- | --- | --- | --- | --- | --- |
| Multi-channel support | Channel workspaces can be created, listed, and viewed through a read-only channel profile registry. | `channel_workspace.py:220`, `:233`, `:254`; `channel_profile_registry.py`; `legacy/ui_server.py` | UI and docs treat channels as generic first-class objects. | Runtime launcher and defaults still focus Mist; no create/edit profile management exists. | Second channel setup may require code/path knowledge. | Define owner-approved channel profile lifecycle milestone later. |
| Channel-specific policy | Policy exists in Mist prompts and is separated from generic core in the read-only channel profile view. | `mist_of_ages_assisted_content/v3/prompts/`; `channel_profile_registry.py`; `tests/unit/test_channel_profile_registry_view.py` | Policy lives in versioned channel/workflow profiles. | No persistent channel-policy schema yet; the view derives Mist policy from existing sources. | Future niches may inherit history-specific constraints accidentally if lifecycle work is started without a schema decision. | Keep second profile unselected until owner approves a profile-schema or lifecycle slice. |
| Niche discovery | Legacy scan and competitor commands exist, and canonical `market_candidates.json` evidence is visible through a read-only Niche Opportunity Evidence API/UI. | `youtube_topic_opportunity_scan.py:16`; `youtube_competitor_probe.py:17`; `niche_opportunity_registry.py`; `legacy/ui_server.py`; `tests/unit/test_niche_opportunity_registry_view.py` | Niche opportunity is a reviewed product entity. | Evidence can be inspected, but there is still no first-class `niche_opportunity` lifecycle, create/edit/approve/reject flow, scan launcher, or second-niche selection. | Operator can inspect candidates without mutation, but durable review state is still outside this slice. | Define owner-approved `niche_opportunity` lifecycle and persisted review contract later. |
| Topic opportunity engine | Topic candidate approval service exists, and `topic_candidates.json` can appear in the opportunity evidence registry as `TOPIC_LEVEL_NOT_NICHE_LEVEL`. | `topic_decision/service.py:87` to `:103`; `niche_opportunity_registry.py`; `tests/unit/test_niche_opportunity_registry_view.py` | Topic candidate links discovery evidence to workflow input. | Discovery and approval are not fully unified, and topic candidates are not relabeled as niche opportunities. | Weak traceability from market signal to final project if operators skip explicit approval. | Document topic candidate input sources and required evidence. |
| Workflow registry | Registry and loader exist. | `channel_workflow.py:94`, `:171`; `registry.json` | Generic profile registry with UI selection and immutable versions. | Current registry has one workflow family and Mist default. | New workflows may be bolted on inconsistently. | Implement read-only registry view for active profiles, with tests. |
| Workflow versioning | Version and digest checks exist. | `channel_workflow.py:405`, `:422`, `:435`, `:495` | Every project pins immutable workflow profile version. | Semantics are in code, not durable product docs until this draft. | Operators may treat drafts as live. | Add tests that profile docs match registry semantics. |
| Registry UI | Read-only channel profile, workflow profile, and niche/topic evidence registry views exist. | `channel_workflow.py:536`; `channel_profile_registry.py`; `niche_opportunity_registry.py`; `legacy/ui_server.py`; `tests/unit/test_workflow_profile_registry_view.py`; `tests/unit/test_channel_profile_registry_view.py`; `tests/unit/test_niche_opportunity_registry_view.py` | Productized profile selector, opportunity review, and future version-management workflow. | Create/edit/delete/activate/version-management and opportunity review actions remain intentionally absent. | Operators can inspect current profile and evidence metadata, but cannot manage future profile/opportunity lifecycle yet. | Define owner-approved create/edit/version-management or opportunity-review milestone later. |
| Channel profile visibility | Read-only channel profile registry view exists for registered channel workspaces. | `channel_profile_registry.py`; `legacy/ui_server.py`; `tests/unit/test_channel_profile_registry_view.py` | Operators can inspect channel identity, workspace, binding, learnings, and policy boundary. | Create/edit/delete/profile-schema management remain intentionally absent. | Operators can inspect Mist, but cannot onboard or manage a second profile from this milestone. | Owner chooses next channel-profile lifecycle slice or a different small milestone. |
| Prompt versioning | Prompt set metadata exists inside workflow definitions. | `channel_workflow.py:231` to `:255`; `v3/workflow.json:21` | Prompt bundles versioned and tied to workflow profiles. | Prompt/model profile abstraction is partial; prompt boundary is not separately visible in UI. | Model/prompt swaps may alter behavior without clear version bump. | Add prompt set summary to workflow profile read model. |
| GPT 5.6 Sol runner | Not implemented as a named execution profile in code. | No matching implementation found in current audited paths. | GPT 5.6 Sol can be a model execution profile for the same workflow. | Current workflow stores historical required model names; execution profile abstraction is missing. | Collapsing all stages into one prompt would lose approvals. | Add docs-only execution profile example, then tests before code. |
| Stage artifacts | Artifacts are declared and candidate revisions are stored. | `v3/workflow.json:29`; `channel_workflow_write.py:2557` | Artifacts are stable, profile-defined, and resumable. | Artifact lifecycle is generic but not presented as product contract. | Operator confusion around candidate vs approved output. | Add glossary and UI labels for candidate/stable artifacts. |
| Approval gates | Candidate save, approve, reject exist. | `channel_workflow_write.py:3177`, `:3201`; `legacy/ui_server.py:1473` to `:1488` | Gates are profile-declared and operator visible. | Gate policy is split between workflow data and writer logic. | Invalid approvals if future profiles omit needed gates. | Add gate summary to workflow profile contract tests. |
| Resume | Workflow state has revisions and available actions. | `channel_workflow_write.py:1113`, `:1122` | Resume-safe runs with explicit `workflow_run_id`. | No explicit run identity yet. | Harder to audit repeated attempts. | Define run identity without changing stable package format. |
| UI operation | Legacy UI has v2 API, workflow decisions, and package views. | `legacy/ui_server.py:1157`, `:1369`, `:1473`, `:4863` | UI-first multi-channel, multi-profile operation. | UI is functional but large and Mist-defaulted. | Future profile work could become fragile. | Add read-only profile selector before editable behavior. |
| Package export | Three-file package export and validation exist. | `production_handoff/exporters.py:12`; `production_package/service.py:15`; `channel_production_export.py:333` | Preserve Production Package 1.0.0 compatibility. | No gap for current supported baseline. | Contract change would affect YouTube Auto. | Do not modify package contract in next slice. |
| Analytics/feedback references | Later-stage contracts are draft/not implemented per Studio docs. | `studio-control/RELEASE_COMPATIBILITY_MATRIX.md`; `.ai/STATE.md` | Learning integration handled only after approved milestone. | No implemented Studio Learning feedback loop. | Overclaiming would corrupt compatibility status. | Keep out of scope. |
| Second pilot niche | No second pilot niche selected. | Owner task constraints; no source implementation evidence. | Future owner-selected channel or niche profile. | Owner decision required. | Premature selection could bake unreviewed niche assumptions into core. | Owner chooses second pilot niche later. |

## Current Workflow Implementation

The current Research System workflow implementation is not merely a prompt blob. It includes:

- registry validation and digest checks;
- project workflow binding;
- workflow definition validation;
- candidate revision storage;
- approve/reject decisions;
- stable artifact checks;
- package summary and download support.

This supports a clean next step: keep the existing Mist V3 workflow visible as the first explicit workflow profile, then generalize from that profile without changing the Production Package contract.

Evidence verdict for the completed read-only slices: the current code has a workflow registry and version loader, active Mist V3 metadata, definition digest checks, enough display metadata for read-only channel/workflow views, and a read-only evidence view over canonical `market_candidates.json` plus `topic_candidates.json`. `MARKET_CANDIDATE` records are shown as `NICHE_LEVEL`; `TOPIC_CANDIDATE` records remain `TOPIC_LEVEL_NOT_NICHE_LEVEL`. These slices did not require schema changes, package export changes, provider scans, external system changes, or runtime project mutation.

## Recommended Next Implementation Slice

Owner-confirmed next slice required. Do not start create/edit/version-management, second niche, Learning integration, or shared contract expansion without owner approval.
