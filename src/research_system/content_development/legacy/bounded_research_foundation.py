from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import threading
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..workspace.legacy_adapter import ensure_workflow_assets
from . import (
    channel_profile_lifecycle,
    channel_project_bootstrap,
    channel_workflow,
    channel_workspace,
    niche_opportunity_registry,
    opportunity_review_ledger,
    research_execution_plan,
)


WORKFLOW_PROFILE_ID = "research_foundation_zero_provider"
WORKFLOW_VERSION = "1"
WORKFLOW_DEFINITION_SHA256 = (
    "D307EAE816E03A13A1568B5062538CBA6BD32994B5268398E6B0C8BCBC97C83E"
)
STAGE_ID = "build_research_foundation"
AUTHORIZATION_DECISION = "AUTHORIZE_BOUNDED_RESEARCH_RUN"
EXECUTION_SCHEMA_NAME = "bounded-research-stage-execution"
ARTIFACT_SCHEMA_NAME = "research-foundation-artifact"
SCHEMA_VERSION = "1.0.0"
RUN_DIRECTORY = "research/research_foundation_v1"
EXECUTION_FILENAME = "execution.json"
ARTIFACT_FILENAME = "research_foundation.json"
ARTIFACT_RELATIVE_PATH = f"{RUN_DIRECTORY}/{ARTIFACT_FILENAME}"
COMMAND_FIELDS = {
    "expected_plan_fingerprint",
    "workflow_binding",
    "stage_id",
    "authorization",
    "provider_budget",
    "stop_after_stage",
}
_EXECUTION_LOCK = threading.RLock()


class BoundedResearchFoundationError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _error(code: str, message: str, status: int = 400) -> BoundedResearchFoundationError:
    return BoundedResearchFoundationError(code, message, status)


def _require_text(value: Any, field_name: str, *, maximum: int = 256) -> str:
    if not isinstance(value, str) or not value.strip():
        raise _error("INVALID_BOUNDED_RESEARCH_COMMAND", f"{field_name} is required.")
    normalized = value.strip()
    if len(normalized) > maximum:
        raise _error(
            "INVALID_BOUNDED_RESEARCH_COMMAND",
            f"{field_name} exceeds {maximum} characters.",
        )
    return normalized


def _require_sha256(value: Any, field_name: str) -> str:
    normalized = _require_text(value, field_name, maximum=64)
    if len(normalized) != 64:
        raise _error(
            "INVALID_BOUNDED_RESEARCH_COMMAND",
            f"{field_name} must be a SHA-256 fingerprint.",
        )
    try:
        int(normalized, 16)
    except ValueError as exc:
        raise _error(
            "INVALID_BOUNDED_RESEARCH_COMMAND",
            f"{field_name} must be a SHA-256 fingerprint.",
        ) from exc
    return normalized.lower()


def _validate_timestamp(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value:
        raise _error(
            "BOUNDED_RESEARCH_SCHEMA_INVALID",
            f"{field_name} must be a timezone-aware timestamp.",
            500,
        )
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise _error(
            "BOUNDED_RESEARCH_SCHEMA_INVALID",
            f"{field_name} must be a timezone-aware timestamp.",
            500,
        ) from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise _error(
            "BOUNDED_RESEARCH_SCHEMA_INVALID",
            f"{field_name} must be a timezone-aware timestamp.",
            500,
        )
    return value


def _fingerprint(value: Any) -> str:
    payload = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _normalize_command(command: Any) -> dict[str, Any]:
    if not isinstance(command, dict) or set(command) != COMMAND_FIELDS:
        raise _error(
            "INVALID_BOUNDED_RESEARCH_COMMAND",
            "The bounded command must contain only the complete execution fields.",
        )
    binding = command["workflow_binding"]
    binding_fields = {
        "workflow_profile_id",
        "workflow_version",
        "workflow_definition_sha256",
    }
    if not isinstance(binding, dict) or set(binding) != binding_fields:
        raise _error(
            "EXPLICIT_WORKFLOW_BINDING_REQUIRED",
            "A complete explicit workflow profile identity, version, and SHA is required.",
        )
    normalized_binding = {
        "workflow_profile_id": _require_text(
            binding["workflow_profile_id"],
            "workflow_binding.workflow_profile_id",
            maximum=128,
        ),
        "workflow_version": _require_text(
            binding["workflow_version"],
            "workflow_binding.workflow_version",
            maximum=32,
        ),
        "workflow_definition_sha256": _require_sha256(
            binding["workflow_definition_sha256"],
            "workflow_binding.workflow_definition_sha256",
        ).upper(),
    }
    stage_id = _require_text(command["stage_id"], "stage_id", maximum=128)
    if stage_id != STAGE_ID:
        raise _error(
            "UNSUPPORTED_BOUNDED_RESEARCH_STAGE",
            f"The only supported bounded stage is {STAGE_ID}.",
            409,
        )
    provider_budget = command["provider_budget"]
    if isinstance(provider_budget, bool) or not isinstance(provider_budget, int):
        raise _error(
            "INVALID_BOUNDED_RESEARCH_COMMAND",
            "provider_budget must be the integer 0.",
        )
    if provider_budget != 0:
        raise _error(
            "PROVIDER_BUDGET_NOT_ALLOWED",
            "This stage requires provider_budget=0 and cannot spend provider calls.",
            409,
        )
    if command["stop_after_stage"] is not True:
        raise _error(
            "STOP_AFTER_STAGE_REQUIRED",
            "stop_after_stage must be true for this bounded executor.",
            409,
        )
    authorization = command["authorization"]
    authorization_fields = {
        "decision",
        "authorized_by",
        "authorization_reference",
    }
    if not isinstance(authorization, dict) or set(authorization) != authorization_fields:
        raise _error(
            "OWNER_AUTHORIZATION_REQUIRED",
            "authorization must contain decision, authorized_by, and authorization_reference.",
            403,
        )
    decision = _require_text(
        authorization["decision"],
        "authorization.decision",
        maximum=64,
    )
    if decision != AUTHORIZATION_DECISION:
        raise _error(
            "OWNER_AUTHORIZATION_REQUIRED",
            f"authorization.decision must be {AUTHORIZATION_DECISION}.",
            403,
        )
    return {
        "expected_plan_fingerprint": _require_sha256(
            command["expected_plan_fingerprint"],
            "expected_plan_fingerprint",
        ),
        "workflow_binding": normalized_binding,
        "stage_id": stage_id,
        "authorization": {
            "decision": decision,
            "authorized_by": _require_text(
                authorization["authorized_by"],
                "authorization.authorized_by",
                maximum=120,
            ),
            "authorization_reference": _require_text(
                authorization["authorization_reference"],
                "authorization.authorization_reference",
                maximum=256,
            ),
        },
        "provider_budget": 0,
        "stop_after_stage": True,
    }


def _resolve_project(root: Path, channel_id: str, project_id: str) -> dict[str, Any]:
    try:
        channel_id = channel_workspace.validate_channel_slug(channel_id)
        project_id = channel_workspace.validate_channel_slug(project_id)
    except channel_workspace.ChannelWorkspaceError as exc:
        raise _error(
            "INVALID_BOUNDED_RESEARCH_COMMAND",
            "channel_id and project_id must use canonical identity syntax.",
        ) from exc
    try:
        projects = channel_project_bootstrap.list_project_bootstraps(root, channel_id)
    except channel_project_bootstrap.ChannelProjectBootstrapError as exc:
        raise _error("PROJECT_LIFECYCLE_INVALID", exc.message, exc.status) from exc
    bootstrap = next(
        (item for item in projects if item["project_id"] == project_id),
        None,
    )
    if bootstrap is None:
        raise _error(
            "BOOTSTRAPPED_PROJECT_NOT_FOUND",
            "The requested bootstrapped project was not found.",
            404,
        )
    if bootstrap["bootstrap_state"] != channel_project_bootstrap.BOOTSTRAP_STATE:
        raise _error(
            "PROJECT_LIFECYCLE_INVALID",
            "The project is not in the BOOTSTRAPPED state.",
            409,
        )
    if bootstrap["research"] != {
        "status": channel_project_bootstrap.RESEARCH_STATE,
        "started_at": None,
    }:
        raise _error(
            "PROJECT_LIFECYCLE_INVALID",
            "The project is not at the permitted NOT_STARTED research boundary.",
            409,
        )
    project_dir = (root / bootstrap["workspace_path"]).resolve()
    projects_dir = channel_workspace.canonical_channel_paths(
        root,
        bootstrap["channel_profile_lineage"]["channel_slug"],
    ).projects_dir.resolve()
    try:
        project_dir.relative_to(projects_dir)
    except ValueError as exc:
        raise _error(
            "PROJECT_LIFECYCLE_INVALID",
            "The project workspace is outside the canonical channel workspace.",
            500,
        ) from exc
    bootstrap_path = project_dir / channel_project_bootstrap.MANIFEST_FILENAME
    return {
        "channel_id": channel_id,
        "project_id": project_id,
        "bootstrap": bootstrap,
        "bootstrap_path": bootstrap_path,
        "bootstrap_sha256": hashlib.sha256(bootstrap_path.read_bytes()).hexdigest(),
        "project_dir": project_dir,
    }


def _verify_plan(
    root: Path,
    resolved: dict[str, Any],
    expected_plan_fingerprint: str,
) -> dict[str, Any]:
    try:
        plan = research_execution_plan.get_research_execution_plan(
            root,
            resolved["channel_id"],
            resolved["project_id"],
        )
    except research_execution_plan.ResearchExecutionPlanError as exc:
        raise _error("RESEARCH_PLAN_INVALID", exc.message, exc.status) from exc
    if plan is None:
        raise _error("RESEARCH_PLAN_NOT_FOUND", "The Research Execution Plan was not found.", 404)
    if plan["plan_fingerprint"] != expected_plan_fingerprint:
        raise _error(
            "STALE_RESEARCH_PLAN",
            "The expected Research Execution Plan fingerprint does not match.",
            409,
        )
    if plan["plan_state"] != research_execution_plan.PLAN_STATE:
        raise _error("RESEARCH_PLAN_INVALID", "The plan is not in PLAN_CREATED.", 409)
    if plan["research"] != {"status": "NOT_STARTED", "started_at": None}:
        raise _error("RESEARCH_PLAN_INVALID", "The plan research state is not NOT_STARTED.", 409)
    if not plan["research_objective"]:
        raise _error(
            "RESEARCH_OBJECTIVE_REQUIRED",
            "The bounded stage requires an approved research objective.",
            409,
        )
    if (
        plan["lineage"]["project_bootstrap"]["manifest_sha256"]
        != resolved["bootstrap_sha256"]
    ):
        raise _error(
            "STALE_PROJECT_BOOTSTRAP",
            "The project bootstrap no longer matches plan lineage.",
            409,
        )
    return plan


def _verify_workflow(root: Path, binding: dict[str, str]) -> dict[str, Any]:
    if (
        binding["workflow_profile_id"] != WORKFLOW_PROFILE_ID
        or binding["workflow_version"] != WORKFLOW_VERSION
        or binding["workflow_definition_sha256"] != WORKFLOW_DEFINITION_SHA256
    ):
        raise _error(
            "UNSUPPORTED_BOUNDED_WORKFLOW",
            "The bounded executor accepts only the zero-provider research foundation workflow.",
            409,
        )
    try:
        ensure_workflow_assets(root)
        registry = channel_workflow.load_workflow_registry(root)
        entry = registry["workflows"].get(binding["workflow_profile_id"])
        version = (
            entry["versions"].get(binding["workflow_version"])
            if entry is not None
            else None
        )
        if version is None or version["status"] != "ACTIVE":
            raise _error(
                "WORKFLOW_BINDING_INVALID",
                "The explicit workflow binding is not active.",
                409,
            )
        if version["definition_sha256"] != binding["workflow_definition_sha256"]:
            raise _error(
                "WORKFLOW_BINDING_INVALID",
                "The explicit workflow definition SHA does not match the registry.",
                409,
            )
        definition = channel_workflow.load_workflow_definition(
            root,
            binding["workflow_profile_id"],
            binding["workflow_version"],
        )
    except ValueError as exc:
        raise _error("WORKFLOW_BINDING_INVALID", str(exc), 409) from exc
    except channel_workflow.ChannelWorkflowError as exc:
        raise _error("WORKFLOW_BINDING_INVALID", exc.message, exc.status) from exc
    if len(definition["steps"]) != 1:
        raise _error(
            "WORKFLOW_DEFINITION_INVALID",
            "The bounded workflow must expose exactly one stage.",
            409,
        )
    step = definition["steps"][0]
    if (
        step["step_id"] != STAGE_ID
        or step["required_model"] != "NONE"
        or step["output_artifact_ids"] != ["research_foundation"]
    ):
        raise _error(
            "WORKFLOW_DEFINITION_INVALID",
            "The bounded workflow stage contract is not supported.",
            409,
        )
    artifact = next(
        item
        for item in definition["artifacts"]
        if item["artifact_id"] == "research_foundation"
    )
    if artifact["relative_path"] != ARTIFACT_RELATIVE_PATH:
        raise _error(
            "WORKFLOW_DEFINITION_INVALID",
            "The research foundation output path is not canonical.",
            409,
        )
    return definition


def _resolve_evidence(root: Path, channel_id: str) -> dict[str, Any]:
    try:
        profile = channel_profile_lifecycle.get_lifecycle_profile(root, channel_id)
    except channel_profile_lifecycle.ChannelProfileLifecycleError as exc:
        raise _error("CHANNEL_PROFILE_INVALID", exc.message, exc.status) from exc
    if profile is None:
        raise _error("CHANNEL_PROFILE_NOT_FOUND", "The Channel Profile was not found.", 404)
    lineage = profile["source_lineage"]
    registry = niche_opportunity_registry.build_niche_opportunity_registry_view(root)
    opportunity = next(
        (
            item
            for item in registry.get("records", [])
            if item.get("opportunity_id") == lineage["opportunity_id"]
        ),
        None,
    )
    if opportunity is None:
        raise _error(
            "SOURCE_OPPORTUNITY_NOT_FOUND",
            "The persisted source opportunity could not be resolved.",
            409,
        )
    review = opportunity_review_ledger.build_review_view(
        root,
        opportunity["safe_read_key"],
    )
    if not review.get("eligible") or review.get("latest_event") is None:
        raise _error(
            "REVIEW_LINEAGE_INVALID",
            "The persisted opportunity review event is unavailable.",
            409,
        )
    if review["current_source_fingerprint"] != lineage["source_fingerprint"]:
        raise _error(
            "STALE_SOURCE_OPPORTUNITY",
            "The source opportunity fingerprint changed after Channel Profile creation.",
            409,
        )
    latest_event = review["latest_event"]
    if latest_event["event_id"] != lineage["review_event_id"]:
        raise _error(
            "STALE_REVIEW_LINEAGE",
            "The Channel Profile review event is no longer current.",
            409,
        )
    return {
        "profile": profile,
        "opportunity": opportunity,
        "review_event": latest_event,
        "source_fingerprint": review["current_source_fingerprint"],
    }


def _evidence_inventory(opportunity: dict[str, Any], review_event: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "evidence_id": "source_opportunity_identity",
            "classification": "PERSISTED_SOURCE_EVIDENCE",
            "source_ref": opportunity["source_ref"],
            "status": "AVAILABLE",
            "facts": {
                "opportunity_id": opportunity["opportunity_id"],
                "label": opportunity["label"],
                "source_type": opportunity["source_type"],
                "validation_state": opportunity["validation_state"],
            },
        },
        {
            "evidence_id": "public_demand",
            "classification": "PERSISTED_SOURCE_EVIDENCE",
            "source_ref": opportunity["source_ref"],
            "status": opportunity["demand_evidence_summary"]["status"],
            "facts": deepcopy(opportunity["demand_evidence_summary"]),
        },
        {
            "evidence_id": "competition",
            "classification": "PERSISTED_SOURCE_EVIDENCE",
            "source_ref": opportunity["source_ref"],
            "status": opportunity["competition_evidence_summary"]["status"],
            "facts": deepcopy(opportunity["competition_evidence_summary"]["metrics"]),
        },
        {
            "evidence_id": "trend_freshness",
            "classification": "PERSISTED_SOURCE_EVIDENCE",
            "source_ref": opportunity["source_ref"],
            "status": opportunity["trend_freshness_evidence"]["status"],
            "facts": deepcopy(opportunity["trend_freshness_evidence"]["metrics"]),
        },
        {
            "evidence_id": "audience_context",
            "classification": "PERSISTED_SOURCE_EVIDENCE",
            "source_ref": opportunity["source_ref"],
            "status": "AVAILABLE",
            "facts": deepcopy(opportunity["audience_or_market"]),
        },
        {
            "evidence_id": "owner_review",
            "classification": "OWNER_REVIEW_DECISION",
            "source_ref": "operator_reviews/opportunity_review_ledger.v1.json",
            "status": review_event["new_state"],
            "facts": {
                "review_event_id": review_event["event_id"],
                "previous_state": review_event["previous_state"],
                "new_state": review_event["new_state"],
                "reviewer": review_event["reviewer"],
                "reviewed_at": review_event["reviewed_at"],
                "reason": review_event["reason"],
            },
        },
    ]


def _build_artifact(
    *,
    resolved: dict[str, Any],
    plan: dict[str, Any],
    binding: dict[str, str],
    authorization: dict[str, str],
    evidence: dict[str, Any],
    created_at: str,
) -> dict[str, Any]:
    opportunity = evidence["opportunity"]
    review_event = evidence["review_event"]
    seed_queries = opportunity["audience_or_market"]["seed_queries"]
    primary_query = seed_queries[0] if seed_queries else opportunity["label"]
    historical_fixture = opportunity["label"] == "soldiers_following_generals"
    artifact = {
        "schema_name": ARTIFACT_SCHEMA_NAME,
        "schema_version": SCHEMA_VERSION,
        "channel_id": resolved["channel_id"],
        "project_id": resolved["project_id"],
        "plan_fingerprint": plan["plan_fingerprint"],
        "workflow_binding": deepcopy(binding),
        "execution_authorization": {
            **deepcopy(authorization),
            "authorized_at": created_at,
        },
        "research_objective": plan["research_objective"],
        "source_opportunity": {
            "opportunity_id": opportunity["opportunity_id"],
            "source_ref": opportunity["source_ref"],
            "source_fingerprint": evidence["source_fingerprint"],
            "label": opportunity["label"],
            "status": opportunity["status"],
        },
        "review_lineage": {
            "review_event_id": review_event["event_id"],
            "review_state": review_event["new_state"],
            "reviewer": review_event["reviewer"],
            "reviewed_at": review_event["reviewed_at"],
            "reason": review_event["reason"],
        },
        "evidence_inventory": _evidence_inventory(opportunity, review_event),
        "factual_context": {
            "market": {
                "label": opportunity["label"],
                "status": opportunity["status"],
                "source_classification": opportunity["source_classification"],
                "linked_topic_candidate_count": opportunity[
                    "linked_topic_candidate_count"
                ],
            },
            "audience": deepcopy(opportunity["audience_or_market"]),
            "demand": deepcopy(opportunity["demand_evidence_summary"]),
            "competition": deepcopy(opportunity["competition_evidence_summary"]),
            "trend": deepcopy(opportunity["trend_freshness_evidence"]),
        },
        "evidence_gaps": [
            {
                "field": "production_fit",
                "status": "NOT_PROVEN",
                "reason": "Persisted opportunity evidence does not prove production fit.",
            },
            {
                "field": (
                    "historical_claim_evidence"
                    if historical_fixture
                    else "factual_claim_evidence"
                ),
                "status": "NOT_PROVEN",
                "reason": (
                    "No provider-backed or primary-source historical evidence was acquired."
                    if historical_fixture
                    else "No external or primary-source factual evidence was acquired."
                ),
            },
            {
                "field": "topic_specificity",
                "status": "NOT_PROVEN",
                "reason": "Niche-level demand does not prove a specific publishable topic.",
            },
            {
                "field": "causal_explanation",
                "status": "NOT_PROVEN",
                "reason": (
                    "Observed market metrics do not prove why soldiers followed generals."
                    if historical_fixture
                    else "Observed market metrics do not prove the answer to the research question."
                ),
            },
        ],
        "bounded_research_questions": [
            {
                "question_id": (
                    "question:historical_mechanisms"
                    if historical_fixture
                    else "question:evidence_requirements"
                ),
                "classification": "DERIVED_PLANNING_QUESTION",
                "evidence_status": "NOT_EVIDENCE",
                "question": (
                    (
                        "Which documented institutional, financial, and personal-loyalty "
                        "mechanisms led Roman soldiers to follow individual generals?"
                    )
                    if historical_fixture
                    else (
                        "What documented evidence is required to answer: "
                        f"{primary_query.rstrip('?')}?"
                    )
                ),
                "derived_from": [
                    "source_opportunity_identity",
                    "owner_review",
                ],
            },
            {
                "question_id": "question:demand_specificity",
                "classification": "DERIVED_PLANNING_QUESTION",
                "evidence_status": "NOT_EVIDENCE",
                "question": (
                    "Which specific sub-premises retain the observed demand signal "
                    "without overstating topic-level evidence?"
                ),
                "derived_from": [
                    "public_demand",
                    "trend_freshness",
                ],
            },
            {
                "question_id": "question:competition_gap",
                "classification": "DERIVED_PLANNING_QUESTION",
                "evidence_status": "NOT_EVIDENCE",
                "question": (
                    "What factual coverage gaps remain across the "
                    f"{opportunity['competition_evidence_summary']['metrics']['video_count']} "
                    "observed videos and "
                    f"{opportunity['competition_evidence_summary']['metrics']['channel_count']} "
                    "observed channels?"
                ),
                "derived_from": ["competition"],
            },
        ],
        "provider_calls_performed": 0,
        "new_external_evidence_acquired": False,
        "created_at": created_at,
        "artifact_fingerprint": "",
    }
    artifact["artifact_fingerprint"] = _fingerprint(_artifact_material(artifact))
    return artifact


def _artifact_material(artifact: dict[str, Any]) -> dict[str, Any]:
    material = deepcopy(artifact)
    material.pop("artifact_fingerprint", None)
    material.pop("created_at", None)
    authorization = material.get("execution_authorization")
    if isinstance(authorization, dict):
        authorization.pop("authorized_at", None)
    return material


def validate_research_foundation_artifact(
    artifact: Any,
    *,
    expected_channel_id: str | None = None,
    expected_project_id: str | None = None,
) -> dict[str, Any]:
    required = {
        "schema_name",
        "schema_version",
        "channel_id",
        "project_id",
        "plan_fingerprint",
        "workflow_binding",
        "execution_authorization",
        "research_objective",
        "source_opportunity",
        "review_lineage",
        "evidence_inventory",
        "factual_context",
        "evidence_gaps",
        "bounded_research_questions",
        "provider_calls_performed",
        "new_external_evidence_acquired",
        "created_at",
        "artifact_fingerprint",
    }
    if not isinstance(artifact, dict) or set(artifact) != required:
        raise _error(
            "BOUNDED_RESEARCH_SCHEMA_INVALID",
            "Research foundation artifact has an invalid shape.",
            500,
        )
    if (
        artifact["schema_name"] != ARTIFACT_SCHEMA_NAME
        or artifact["schema_version"] != SCHEMA_VERSION
    ):
        raise _error(
            "BOUNDED_RESEARCH_SCHEMA_INVALID",
            "Research foundation artifact schema is unsupported.",
            500,
        )
    if expected_channel_id is not None and artifact["channel_id"] != expected_channel_id:
        raise _error("BOUNDED_RESEARCH_SCHEMA_INVALID", "Artifact channel identity differs.", 500)
    if expected_project_id is not None and artifact["project_id"] != expected_project_id:
        raise _error("BOUNDED_RESEARCH_SCHEMA_INVALID", "Artifact project identity differs.", 500)
    _validate_timestamp(artifact["created_at"], "artifact.created_at")
    if artifact["provider_calls_performed"] != 0:
        raise _error("BOUNDED_RESEARCH_SCHEMA_INVALID", "Artifact provider count must be 0.", 500)
    if artifact["new_external_evidence_acquired"] is not False:
        raise _error(
            "BOUNDED_RESEARCH_SCHEMA_INVALID",
            "Artifact external evidence flag must be false.",
            500,
        )
    if not artifact["evidence_inventory"] or not artifact["bounded_research_questions"]:
        raise _error(
            "BOUNDED_RESEARCH_SCHEMA_INVALID",
            "Artifact must contain evidence and bounded research questions.",
            500,
        )
    for item in artifact["bounded_research_questions"]:
        if (
            item.get("classification") != "DERIVED_PLANNING_QUESTION"
            or item.get("evidence_status") != "NOT_EVIDENCE"
        ):
            raise _error(
                "BOUNDED_RESEARCH_SCHEMA_INVALID",
                "Derived research questions must remain distinct from evidence.",
                500,
            )
    if not any(item.get("status") == "NOT_PROVEN" for item in artifact["evidence_gaps"]):
        raise _error(
            "BOUNDED_RESEARCH_SCHEMA_INVALID",
            "Artifact must retain explicit NOT_PROVEN evidence gaps.",
            500,
        )
    expected_fingerprint = _fingerprint(_artifact_material(artifact))
    if artifact["artifact_fingerprint"] != expected_fingerprint:
        raise _error(
            "BOUNDED_RESEARCH_SCHEMA_INVALID",
            "Artifact fingerprint does not match canonical content.",
            500,
        )
    return artifact


def _build_execution(
    *,
    resolved: dict[str, Any],
    plan: dict[str, Any],
    command: dict[str, Any],
    artifact: dict[str, Any],
    created_at: str,
) -> dict[str, Any]:
    request_fingerprint = _fingerprint(
        {
            "channel_id": resolved["channel_id"],
            "project_id": resolved["project_id"],
            **deepcopy(command),
        }
    )
    return {
        "schema_name": EXECUTION_SCHEMA_NAME,
        "schema_version": SCHEMA_VERSION,
        "channel_id": resolved["channel_id"],
        "project_id": resolved["project_id"],
        "plan_fingerprint": plan["plan_fingerprint"],
        "workflow_binding": deepcopy(command["workflow_binding"]),
        "stage_id": command["stage_id"],
        "authorization": {
            **deepcopy(command["authorization"]),
            "authorized_at": created_at,
        },
        "provider_budget": 0,
        "provider_calls_performed": 0,
        "stop_after_stage": True,
        "execution_state": "COMPLETED",
        "result": {
            "artifact_path": ARTIFACT_RELATIVE_PATH,
            "artifact_fingerprint": artifact["artifact_fingerprint"],
            "completed_stage_count": 1,
            "downstream_stage_count": 0,
            "next_stage_authorized": False,
        },
        "request_fingerprint": request_fingerprint,
        "created_at": created_at,
        "updated_at": created_at,
    }


def validate_execution_record(record: Any) -> dict[str, Any]:
    required = {
        "schema_name",
        "schema_version",
        "channel_id",
        "project_id",
        "plan_fingerprint",
        "workflow_binding",
        "stage_id",
        "authorization",
        "provider_budget",
        "provider_calls_performed",
        "stop_after_stage",
        "execution_state",
        "result",
        "request_fingerprint",
        "created_at",
        "updated_at",
    }
    if not isinstance(record, dict) or set(record) != required:
        raise _error(
            "BOUNDED_RESEARCH_SCHEMA_INVALID",
            "Bounded execution record has an invalid shape.",
            500,
        )
    if (
        record["schema_name"] != EXECUTION_SCHEMA_NAME
        or record["schema_version"] != SCHEMA_VERSION
        or record["stage_id"] != STAGE_ID
        or record["execution_state"] != "COMPLETED"
        or record["provider_budget"] != 0
        or record["provider_calls_performed"] != 0
        or record["stop_after_stage"] is not True
    ):
        raise _error(
            "BOUNDED_RESEARCH_SCHEMA_INVALID",
            "Bounded execution record violates the stage contract.",
            500,
        )
    if record["result"] != {
        "artifact_path": ARTIFACT_RELATIVE_PATH,
        "artifact_fingerprint": record["result"].get("artifact_fingerprint"),
        "completed_stage_count": 1,
        "downstream_stage_count": 0,
        "next_stage_authorized": False,
    }:
        raise _error(
            "BOUNDED_RESEARCH_SCHEMA_INVALID",
            "Bounded execution result violates the stop boundary.",
            500,
        )
    _require_sha256(record["plan_fingerprint"], "record.plan_fingerprint")
    _require_sha256(record["request_fingerprint"], "record.request_fingerprint")
    _require_sha256(
        record["result"]["artifact_fingerprint"],
        "record.result.artifact_fingerprint",
    )
    _validate_timestamp(record["created_at"], "record.created_at")
    _validate_timestamp(record["updated_at"], "record.updated_at")
    return record


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def _load_result(run_dir: Path) -> dict[str, Any]:
    execution_path = run_dir / EXECUTION_FILENAME
    artifact_path = run_dir / ARTIFACT_FILENAME
    if not execution_path.is_file() or not artifact_path.is_file():
        raise _error(
            "BOUNDED_RESEARCH_RESULT_INVALID",
            "The bounded execution directory is incomplete.",
            500,
        )
    try:
        execution = json.loads(execution_path.read_text(encoding="utf-8"))
        artifact = json.loads(artifact_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise _error(
            "BOUNDED_RESEARCH_RESULT_INVALID",
            "The bounded execution result is malformed.",
            500,
        ) from exc
    validate_execution_record(execution)
    validate_research_foundation_artifact(
        artifact,
        expected_channel_id=execution["channel_id"],
        expected_project_id=execution["project_id"],
    )
    if execution["result"]["artifact_fingerprint"] != artifact["artifact_fingerprint"]:
        raise _error(
            "BOUNDED_RESEARCH_RESULT_INVALID",
            "Execution and artifact fingerprints differ.",
            500,
        )
    return {"execution": execution, "artifact": artifact}


def get_bounded_research_foundation(
    root: Path | str,
    channel_id: str,
    project_id: str,
) -> dict[str, Any] | None:
    resolved = _resolve_project(Path(root).resolve(), channel_id, project_id)
    run_dir = resolved["project_dir"] / RUN_DIRECTORY
    if not run_dir.exists():
        return None
    return _load_result(run_dir)


def build_bounded_research_foundation_summaries(
    root: Path | str,
    channel_id: str,
) -> list[dict[str, Any]]:
    resolved_root = Path(root).resolve()
    summaries = []
    for bootstrap in channel_project_bootstrap.list_project_bootstraps(
        resolved_root,
        channel_id,
    ):
        project_dir = (resolved_root / bootstrap["workspace_path"]).resolve()
        run_dir = project_dir / RUN_DIRECTORY
        result = _load_result(run_dir) if run_dir.exists() else None
        summaries.append(
            {
                "project_id": bootstrap["project_id"],
                "stage_id": STAGE_ID,
                "expected_artifact_path": ARTIFACT_RELATIVE_PATH,
                "result": result,
            }
        )
    return summaries


def execute_bounded_research_foundation(
    root: Path | str,
    channel_id: str,
    project_id: str,
    command: dict[str, Any],
    *,
    now_iso: str | None = None,
    fail_stage: str | None = None,
) -> dict[str, Any]:
    with _EXECUTION_LOCK:
        resolved_root = Path(root).resolve()
        normalized = _normalize_command(command)
        resolved = _resolve_project(resolved_root, channel_id, project_id)
        plan = _verify_plan(
            resolved_root,
            resolved,
            normalized["expected_plan_fingerprint"],
        )
        _verify_workflow(resolved_root, normalized["workflow_binding"])
        run_dir = resolved["project_dir"] / RUN_DIRECTORY
        request_fingerprint = _fingerprint(
            {
                "channel_id": resolved["channel_id"],
                "project_id": resolved["project_id"],
                **deepcopy(normalized),
            }
        )
        if run_dir.exists():
            existing = _load_result(run_dir)
            if existing["execution"]["request_fingerprint"] == request_fingerprint:
                return existing
            raise _error(
                "BOUNDED_RESEARCH_EXECUTION_CONFLICT",
                "A conflicting bounded execution already exists for this project.",
                409,
            )
        evidence = _resolve_evidence(
            resolved_root,
            resolved["channel_id"],
        )
        timestamp = now_iso or utc_now_iso()
        _validate_timestamp(timestamp, "created_at")
        artifact = _build_artifact(
            resolved=resolved,
            plan=plan,
            binding=normalized["workflow_binding"],
            authorization=normalized["authorization"],
            evidence=evidence,
            created_at=timestamp,
        )
        validate_research_foundation_artifact(
            artifact,
            expected_channel_id=resolved["channel_id"],
            expected_project_id=resolved["project_id"],
        )
        execution = _build_execution(
            resolved=resolved,
            plan=plan,
            command=normalized,
            artifact=artifact,
            created_at=timestamp,
        )
        validate_execution_record(execution)

        research_root = resolved["project_dir"] / "research"
        research_root.mkdir(parents=True, exist_ok=True)
        staged_dir = Path(
            tempfile.mkdtemp(
                prefix=f".{Path(RUN_DIRECTORY).name}.",
                suffix=".staged",
                dir=str(research_root),
            )
        )
        try:
            _write_json(staged_dir / ARTIFACT_FILENAME, artifact)
            if fail_stage == "after_artifact_staged":
                raise OSError("simulated failure after artifact staging")
            _write_json(staged_dir / EXECUTION_FILENAME, execution)
            if fail_stage == "before_publish":
                raise OSError("simulated failure before publish")
            _load_result(staged_dir)
            current_plan = _verify_plan(
                resolved_root,
                resolved,
                normalized["expected_plan_fingerprint"],
            )
            current_evidence = _resolve_evidence(
                resolved_root,
                resolved["channel_id"],
            )
            if current_plan["plan_fingerprint"] != plan["plan_fingerprint"]:
                raise _error(
                    "STALE_RESEARCH_PLAN",
                    "The Research Execution Plan changed during execution.",
                    409,
                )
            if current_evidence["source_fingerprint"] != evidence["source_fingerprint"]:
                raise _error(
                    "STALE_SOURCE_OPPORTUNITY",
                    "Source evidence changed during bounded execution.",
                    409,
                )
            if run_dir.exists():
                raise _error(
                    "BOUNDED_RESEARCH_EXECUTION_CONFLICT",
                    "A bounded execution appeared during publication.",
                    409,
                )
            os.replace(staged_dir, run_dir)
        except BoundedResearchFoundationError:
            raise
        except Exception as exc:
            raise _error(
                "BOUNDED_RESEARCH_WRITE_FAILED",
                "The bounded research result could not be published atomically.",
                500,
            ) from exc
        finally:
            shutil.rmtree(staged_dir, ignore_errors=True)
            try:
                research_root.rmdir()
            except OSError:
                pass
        return _load_result(run_dir)
