# Workflow Profile Contract V1

Status: DRAFT - internal Research System architecture contract only.

This document defines the target shape of a workflow profile. It is not a Studio shared schema and does not modify the supported Production Package 1.0.0 handoff.

## Workflow Definition

A workflow profile definition should contain:

- `workflow_profile_id`: stable workflow family id.
- `workflow_version`: immutable version string.
- `display_name`: operator-facing name.
- `channel_profile_id`: optional default channel profile binding.
- `status`: `DRAFT`, `ACTIVE`, `DEPRECATED`, or `RETIRED`.
- `input_contract`: required project inputs before stage execution.
- `stages`: ordered stage definitions.
- `dependencies`: stage ordering and required upstream approvals.
- `artifacts`: stable output artifact definitions.
- `approval_gates`: stage or package gates that require operator decision.
- `resume_semantics`: how a paused or repeated workflow continues safely.
- `prompt_set`: versioned prompt bundle reference.
- `model_execution_profiles`: allowed model/provider mappings.
- `package_export_contract`: final files and compatibility target.

Current evidence: the existing workflow registry already stores `channel_defaults`, `workflow_id`, `default_version`, version `status`, `definition_path`, and `definition_sha256` in `src/research_system/content_development/prompts/assets/workflows/registry.json`. The loader validates registry and version selection in `src/research_system/content_development/legacy/channel_workflow.py:94`, `:171`, `:405`, `:422`, and `:495`.

## Stage Definition

Each stage should define:

- `stage_id`;
- `display_name`;
- `purpose`;
- `input_artifact_ids`;
- `output_artifact_ids`;
- `dependencies`;
- `status_transitions`;
- `prompt_ref`;
- `parser_or_contract_ref`;
- `approval_required`;
- `blocking_gate`;
- `allowed_execution_profile_ids`.

Existing V3 evidence: Mist of Ages V3 defines `stage_00_premise_gate` and Prompt 1 through Prompt 7 as workflow steps in `src/research_system/content_development/prompts/assets/workflows/mist_of_ages_assisted_content/v3/workflow.json:151`.

## Model Execution Profile

Model choice is an execution profile, not the source of truth. A model execution profile should contain:

- `execution_profile_id`;
- `provider`;
- `model_name`;
- `stage_mapping`;
- `prompt_version`;
- `temperature_or_reasoning_policy`;
- `fallback_policy`;
- `manual_operator_copy_paste_allowed`;
- `independent_red_team_required`;
- `independent_evaluator_profile_id`;
- `input_hashes`;
- `output_hashes`;
- `assurance_limitations`;
- `notes`;
- `status`.

The historical Mist V3 profile maps analysis and research stages to Gemini 3.1 Pro, package and red-team stages to GPT-5.5 Thinking, and writing/finalization stages to Claude Sonnet 4.6 High. Current evidence exists in `mist_of_ages_assisted_content/v3/workflow.json:156`, `:175`, `:199`, `:222`, `:243`, `:261`, `:286`, and `:306`.

A current GPT 5.6 Sol profile may map all production stages to one model when the owner chooses that execution mode. That mapping must still preserve workflow stages, artifacts, approval gates, and red-team separation. It must not collapse the workflow profile into one prompt blob.

Workflow authority is the pinned workflow profile, workflow version, prompt version, artifacts, gates, and operator decisions. Workflow authority is not the model name.

The same model may run multiple stages. GPT 5.6 Sol end-to-end is an execution mapping for the same workflow, not the workflow contract itself. If the same model writes and evaluates a candidate, the execution profile must record the assurance limitation. Independent red-team review requires a separate run or context even when it uses the same provider family.

## Mist Of Ages V3 Reference

Mist of Ages V3 is the first channel workflow profile:

- Stage 0: Premise Gate.
- Prompt 1: Transcript Analyst.
- Prompt 2: Historical Research.
- Prompt 3: Creative Strategist and Package Authority.
- Prompt 4: Retention Architect.
- Prompt 5: Main Writer.
- Prompt 6: Red Team.
- Prompt 7: Finalizer.

Its channel policy includes history positioning, US audience, 2D stick-figure visual compatibility, demand-anchor logic, non-compensable package gates, and final package authority. Evidence lives under `src/research_system/content_development/prompts/assets/workflows/mist_of_ages_assisted_content/v3/`.

## Immutable Version Rules

- A workflow version must not be edited after it is marked `ACTIVE` and used by a project.
- Any change to stage order, artifacts, prompts, gates, model profile assumptions, or package export behavior requires a new workflow version.
- Any prompt update that changes operator instructions, parser expectations, evidence requirements, or output shape requires a new prompt or workflow version.
- Registry hashes must continue to protect definition integrity.
- Existing projects must keep their original `workflow_id`, `workflow_version`, and definition hash.
- A project must pin a workflow profile and version before workflow execution.
- Approved stable outputs must not be mutated in place.
- A rerun after approval must create a new candidate run, revision, or version rather than rewriting the approved output.
- Operator approval remains mandatory for stable output authority.
- Draft workflow profiles must not be reported as implemented until code and tests exist.

## Final Outputs

The current downstream-compatible package remains:

- `content.md`;
- `publishing_package.md`;
- `production_handoff.json`.

Evidence: `src/research_system/production_handoff/exporters.py:12` defines the three final filenames, and `src/research_system/production_handoff/service.py:51` to `:89` emits `production_handoff` schema version `1.0.0`.

## Not Included

- No Learning feedback contract.
- No YouTube Auto importer change.
- No provider lock-in.
- No migration.
- No publish or upload action.
