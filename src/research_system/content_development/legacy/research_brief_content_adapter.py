from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from pathlib import Path
from typing import Any

from . import (
    bounded_research_brief,
    channel_workflow,
    owner_research_brief_flow,
    research_execution_plan,
)


ARTIFACT_SCHEMA_NAME = "research-brief-artifact"
ARTIFACT_SCHEMA_VERSION = "1.0.0"
ACTION = "CONTINUE_TO_CONTENT_WORKFLOW"
SOURCE_REFERENCE_PREFIX = "owner-research-brief"
NAVIGATION_URL = "/?workspace=workflow"


class ResearchBriefContentAdapterError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def _error(code: str, message: str, status: int = 400) -> ResearchBriefContentAdapterError:
    return ResearchBriefContentAdapterError(code, message, status)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _source_reference(public_id: str, artifact_fingerprint: str, artifact_sha256: str) -> str:
    return (
        f"{SOURCE_REFERENCE_PREFIX}:{public_id};"
        f"artifact_fingerprint:{artifact_fingerprint};"
        f"artifact_sha256:{artifact_sha256}"
    )


def _load_brief_context(root: Path, public_id: str) -> dict[str, Any]:
    try:
        public_view = owner_research_brief_flow.get_owner_research_brief(root, public_id)
        safe_id = owner_research_brief_flow._safe_flow_id(public_id)
        record = owner_research_brief_flow._flow_record(root, safe_id)
    except owner_research_brief_flow.OwnerResearchBriefFlowError as exc:
        if exc.code == "RESEARCH_BRIEF_STORAGE_INVALID":
            raise _error(
                "RESEARCH_BRIEF_SCHEMA_INVALID",
                "The selected Research Brief failed schema validation.",
                409,
            ) from exc
        raise _error(exc.code, exc.message, exc.status) from exc
    if record is None or not public_view.get("brief"):
        raise _error("RESEARCH_BRIEF_NOT_READY", "The selected Research Brief is not complete.", 409)

    internal = record.get("internal") or {}
    channel_id = internal.get("channel_id")
    project_id = internal.get("project_id")
    if not isinstance(channel_id, str) or not isinstance(project_id, str):
        raise _error("RESEARCH_BRIEF_LINEAGE_INVALID", "The Research Brief lineage is incomplete.", 500)

    project_dir = owner_research_brief_flow._project_dir(root, record)
    artifact_path = project_dir / bounded_research_brief.ARTIFACT_RELATIVE_PATH
    try:
        artifact = json.loads(artifact_path.read_text(encoding="utf-8"))
        bounded_research_brief.validate_research_brief_artifact(
            artifact,
            expected_channel_id=channel_id,
            expected_project_id=project_id,
        )
    except (OSError, json.JSONDecodeError, bounded_research_brief.BoundedResearchBriefError) as exc:
        raise _error("RESEARCH_BRIEF_SCHEMA_INVALID", "The selected Research Brief failed schema validation.", 409) from exc

    artifact_fingerprint = artifact["artifact_fingerprint"]
    artifact_sha256 = _sha256(artifact_path)
    if record.get("canonical", {}).get("artifact_fingerprint") != artifact_fingerprint:
        raise _error("RESEARCH_BRIEF_LINEAGE_INVALID", "The Research Brief record does not match its canonical artifact.", 409)

    selected_topic = artifact["selected_topic"]
    if not isinstance(selected_topic, dict) or not selected_topic.get("topic_candidate_id"):
        raise _error("RESEARCH_BRIEF_TOPIC_INVALID", "The Research Brief has no supported selected topic.", 409)

    return {
        "public_view": public_view,
        "record": record,
        "artifact": artifact,
        "artifact_path": artifact_path,
        "artifact_fingerprint": artifact_fingerprint,
        "artifact_sha256": artifact_sha256,
        "channel_id": channel_id,
        "project_id": project_id,
        "selected_topic": selected_topic,
    }


def _resolve_binding(root: Path) -> dict[str, str]:
    try:
        binding = channel_workflow.get_channel_default_workflow(root, root.name)
    except channel_workflow.ChannelWorkflowError as exc:
        raise _error("WORKFLOW_NOT_CONFIGURED", "The canonical Content Workflow is not configured.", 409) from exc
    if not binding:
        raise _error("WORKFLOW_NOT_CONFIGURED", "The canonical Content Workflow is not configured.", 409)
    return {
        "workflow_profile_id": binding["workflow_id"],
        "workflow_version": binding["workflow_version"],
        "workflow_definition_sha256": binding["workflow_definition_sha256"],
    }


def _mapped_sections(artifact: dict[str, Any]) -> dict[str, Any]:
    sections = artifact["sections"]
    return {
        "observed_evidence": deepcopy(sections["OBSERVED_EVIDENCE"]),
        "unsupported_sections_not_mapped": [
            "DERIVED_ANALYSIS",
            "NOT_PROVEN",
            "PLANNING_QUESTIONS",
        ],
    }


def continue_owner_research_brief_to_content_workflow(
    root: Path | str,
    public_id: str,
) -> dict[str, Any]:
    resolved_root = Path(root).resolve()
    context = _load_brief_context(resolved_root, public_id)
    binding = _resolve_binding(resolved_root)
    artifact = context["artifact"]
    source_reference = _source_reference(
        public_id,
        context["artifact_fingerprint"],
        context["artifact_sha256"],
    )

    try:
        existing_plan = research_execution_plan.get_research_execution_plan(
            resolved_root,
            context["channel_id"],
            context["project_id"],
        )
        updated_plan = research_execution_plan.propose_workflow_binding(
            resolved_root,
            context["channel_id"],
            context["project_id"],
            binding,
            source_reference=source_reference,
        )
    except research_execution_plan.ResearchExecutionPlanError as exc:
        raise _error(exc.code, exc.message, exc.status) from exc

    was_reused = bool(
        existing_plan
        and existing_plan["workflow"]["status"] == "PROPOSED_BINDING"
        and existing_plan["workflow"]["binding"] == updated_plan["workflow"]["binding"]
        and existing_plan["planning_request"]["request_reference"] == source_reference
    )
    selected_topic = artifact["selected_topic"]
    return {
        "action": ACTION,
        "status": "REUSED" if was_reused else "CREATED",
        "binding_status": "PROPOSED_BINDING",
        "binding": {
            "workflow_profile_id": updated_plan["workflow"]["binding"]["workflow_profile_id"],
            "workflow_version": updated_plan["workflow"]["binding"]["workflow_version"],
            "workflow_definition_sha256": updated_plan["workflow"]["binding"]["workflow_definition_sha256"],
        },
        "project_name": context["record"]["project_name"],
        "selected_topic": selected_topic["topic_label"],
        "topic_candidate_id": selected_topic["topic_candidate_id"],
        "working_title": selected_topic["working_title"],
        "source_brief": {
            "public_id": public_id,
            "schema_name": artifact["schema_name"],
            "schema_version": artifact["schema_version"],
            "artifact_fingerprint": context["artifact_fingerprint"],
            "artifact_sha256": context["artifact_sha256"],
        },
        "lineage": {
            "planning_request_reference": source_reference,
            "source_artifact_fingerprint": context["artifact_fingerprint"],
            "source_artifact_sha256": context["artifact_sha256"],
        },
        "mapped_content_inputs": {
            "project_name": context["record"]["project_name"],
            "research_question": selected_topic["topic_label"],
            "working_title": selected_topic["working_title"],
            "target_market": artifact["audience"]["target_country"],
            "output_language": artifact["audience"]["target_language"],
            "topic_candidate_id": selected_topic["topic_candidate_id"],
        },
        "evidence_boundary": _mapped_sections(artifact),
        "topic_approval": {
            "status": "REQUIRED",
            "auto_approved": False,
            "next_action": "Approve or reject the selected topic through the existing Content Workflow.",
        },
        "current_gate": {
            "code": "EVIDENCE_LIMITED_NOT_SCRIPT_READY",
            "status": "BLOCKED",
            "message": (
                "Historical claims are not yet source-backed. Add evidence through "
                "the existing Content Workflow before narration or package creation can continue."
            ),
        },
        "content_project": {
            "status": "NOT_CREATED_UNTIL_TOPIC_APPROVAL",
            "created": False,
            "reason": "Topic approval remains an explicit operator action.",
        },
        "downstream": {
            "provider_calls": 0,
            "topic_approval_records_created": 0,
            "evidence_ledgers_created": 0,
            "narration_created": 0,
            "production_packages_created": 0,
        },
        "navigation_url": NAVIGATION_URL,
        "plan_fingerprint": updated_plan["plan_fingerprint"],
        "plan_updated_at": updated_plan["updated_at"],
    }
