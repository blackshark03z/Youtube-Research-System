from __future__ import annotations

import hashlib
import json
import os
import tempfile
import threading
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import channel_project_bootstrap, channel_workflow, channel_workspace


SCHEMA_NAME = "research-execution-plan"
SCHEMA_VERSION = "1.0.0"
PLAN_FILENAME = "research_execution_plan.json"
PLAN_STATE = "PLAN_CREATED"
PLANNING_DECISION = "CREATE_RESEARCH_EXECUTION_PLAN"
EXECUTION_AUTHORIZATION_STATE = "NOT_AUTHORIZED"
READINESS_STATE = "NOT_READY"
COMMAND_FIELDS = {
    "planning_request",
    "research_objective",
    "workflow_binding",
    "expected_bootstrap_sha256",
}
PLAN_FIELDS = {
    "schema_name",
    "schema_version",
    "channel_id",
    "project_id",
    "display_title",
    "plan_state",
    "lineage",
    "planning_request",
    "research_objective",
    "proposed_execution_stages",
    "dependencies",
    "readiness",
    "workflow",
    "external_youtube_identity",
    "research",
    "execution_authorization",
    "plan_fingerprint",
    "created_at",
    "updated_at",
}
PROPOSED_EXECUTION_STAGES = [
    {
        "sequence": 1,
        "stage_id": "INPUTS_READY",
        "status": "PROPOSED",
        "depends_on": [
            "RESEARCH_OBJECTIVE_APPROVED",
            "PROJECT_WORKFLOW_BOUND",
            "EXECUTION_AUTHORIZED",
        ],
        "description": "Validate approved research inputs before execution.",
    },
    {
        "sequence": 2,
        "stage_id": "RESEARCHING",
        "status": "PROPOSED",
        "depends_on": ["INPUTS_READY"],
        "description": "Collect and synthesize research evidence under an authorized workflow.",
    },
    {
        "sequence": 3,
        "stage_id": "PACKAGE_REVIEW",
        "status": "PROPOSED",
        "depends_on": ["RESEARCHING"],
        "description": "Review research outputs before any downstream writing or production work.",
    },
]
_PLAN_WRITE_LOCK = threading.RLock()


class ResearchExecutionPlanError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _command_error(message: str) -> ResearchExecutionPlanError:
    return ResearchExecutionPlanError("INVALID_RESEARCH_PLAN_COMMAND", message)


def _schema_error(message: str) -> ResearchExecutionPlanError:
    return ResearchExecutionPlanError("RESEARCH_PLAN_SCHEMA_INVALID", message, 500)


def _require_text(
    value: Any,
    field_name: str,
    *,
    maximum: int,
    stored: bool = False,
) -> str:
    if not isinstance(value, str) or not value.strip():
        error = _schema_error if stored else _command_error
        raise error(f"{field_name} is required.")
    normalized = value.strip()
    if len(normalized) > maximum:
        error = _schema_error if stored else _command_error
        raise error(f"{field_name} exceeds {maximum} characters.")
    return normalized


def _require_timestamp(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise _schema_error(f"{field_name} must be a timezone-aware timestamp.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise _schema_error(f"{field_name} must be a timezone-aware timestamp.") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise _schema_error(f"{field_name} must be a timezone-aware timestamp.")
    return value


def _require_sha256(value: Any, field_name: str, *, stored: bool = False) -> str:
    error = _schema_error if stored else _command_error
    if not isinstance(value, str) or len(value.strip()) != 64:
        raise error(f"{field_name} must be a SHA-256 fingerprint.")
    normalized = value.strip().lower()
    try:
        int(normalized, 16)
    except ValueError as exc:
        raise error(f"{field_name} must be a SHA-256 fingerprint.") from exc
    return normalized


def _normalize_planning_request(value: Any) -> dict[str, str]:
    fields = {"decision", "requested_by", "request_reference"}
    if not isinstance(value, dict) or set(value) != fields:
        raise _command_error(
            "planning_request must contain decision, requested_by, and request_reference."
        )
    decision = _require_text(value["decision"], "planning_request.decision", maximum=64)
    if decision != PLANNING_DECISION:
        raise _command_error(
            f"planning_request.decision must be {PLANNING_DECISION}."
        )
    return {
        "decision": decision,
        "requested_by": _require_text(
            value["requested_by"],
            "planning_request.requested_by",
            maximum=120,
        ),
        "request_reference": _require_text(
            value["request_reference"],
            "planning_request.request_reference",
            maximum=256,
        ),
    }


def _normalize_objective(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise _command_error("research_objective must be null or a string.")
    normalized = value.strip()
    if not normalized:
        return None
    if len(normalized) > 2000:
        raise _command_error("research_objective exceeds 2000 characters.")
    return normalized


def _normalize_workflow_binding(
    root: Path,
    value: Any,
) -> dict[str, str] | None:
    if value is None:
        return None
    fields = {
        "workflow_profile_id",
        "workflow_version",
        "workflow_definition_sha256",
    }
    if not isinstance(value, dict) or set(value) != fields:
        raise _command_error(
            "workflow_binding must contain only workflow_profile_id, workflow_version, "
            "and workflow_definition_sha256."
        )
    workflow_profile_id = _require_text(
        value["workflow_profile_id"],
        "workflow_binding.workflow_profile_id",
        maximum=128,
    )
    workflow_version = _require_text(
        value["workflow_version"],
        "workflow_binding.workflow_version",
        maximum=32,
    )
    definition_sha256 = _require_sha256(
        value["workflow_definition_sha256"],
        "workflow_binding.workflow_definition_sha256",
    ).upper()
    try:
        registry = channel_workflow.load_workflow_registry(root)
        workflow_entry = registry["workflows"].get(workflow_profile_id)
        version_entry = (
            workflow_entry["versions"].get(workflow_version)
            if workflow_entry
            else None
        )
        if (
            version_entry is None
            or version_entry["status"] not in channel_workflow.SUPPORTED_VERSION_STATUSES
        ):
            raise ResearchExecutionPlanError(
                "WORKFLOW_BINDING_INVALID",
                "The explicitly requested workflow binding is not available.",
                409,
            )
        if version_entry["definition_sha256"] != definition_sha256:
            raise ResearchExecutionPlanError(
                "WORKFLOW_BINDING_INVALID",
                "The explicitly requested workflow digest does not match the registry.",
                409,
            )
        definition = channel_workflow.load_workflow_definition(
            root,
            workflow_profile_id,
            workflow_version,
        )
    except channel_workflow.ChannelWorkflowError as exc:
        raise ResearchExecutionPlanError(
            "WORKFLOW_BINDING_INVALID",
            exc.message,
            409,
        ) from exc
    if (
        definition["workflow_id"] != workflow_profile_id
        or definition["workflow_version"] != workflow_version
    ):
        raise ResearchExecutionPlanError(
            "WORKFLOW_BINDING_INVALID",
            "The workflow definition identity does not match the planning request.",
            409,
        )
    return {
        "workflow_profile_id": workflow_profile_id,
        "workflow_version": workflow_version,
        "workflow_definition_sha256": definition_sha256,
    }


def _normalize_command(root: Path, command: Any) -> dict[str, Any]:
    if not isinstance(command, dict):
        raise _command_error("Research plan command must be an object.")
    unknown = sorted(set(command) - COMMAND_FIELDS)
    if unknown:
        raise _command_error(
            f"Unsupported research plan fields: {', '.join(unknown)}."
        )
    return {
        "planning_request": _normalize_planning_request(
            command.get("planning_request")
        ),
        "research_objective": _normalize_objective(
            command.get("research_objective")
        ),
        "workflow_binding": _normalize_workflow_binding(
            root,
            command.get("workflow_binding"),
        ),
        "expected_bootstrap_sha256": _require_sha256(
            command.get("expected_bootstrap_sha256"),
            "expected_bootstrap_sha256",
        ),
    }


def _resolve_project(
    root: Path,
    channel_id: str,
    project_id: str,
) -> dict[str, Any]:
    try:
        channel_id = channel_workspace.validate_channel_slug(channel_id)
        project_id = channel_workspace.validate_channel_slug(project_id)
    except channel_workspace.ChannelWorkspaceError as exc:
        raise _command_error(
            "channel_id and project_id must use the canonical identity syntax."
        ) from exc
    try:
        projects = channel_project_bootstrap.list_project_bootstraps(
            root,
            channel_id,
        )
    except channel_project_bootstrap.ChannelProjectBootstrapError as exc:
        raise ResearchExecutionPlanError(
            "PROJECT_LIFECYCLE_INVALID",
            exc.message,
            exc.status,
        ) from exc
    bootstrap = next(
        (item for item in projects if item["project_id"] == project_id),
        None,
    )
    if bootstrap is None:
        raise ResearchExecutionPlanError(
            "BOOTSTRAPPED_PROJECT_NOT_FOUND",
            "The requested bootstrapped project was not found.",
            404,
        )
    if (
        bootstrap["bootstrap_state"] != channel_project_bootstrap.BOOTSTRAP_STATE
        or bootstrap["research"]
        != {"status": channel_project_bootstrap.RESEARCH_STATE, "started_at": None}
    ):
        raise ResearchExecutionPlanError(
            "PROJECT_LIFECYCLE_INVALID",
            "The project lifecycle does not permit research planning.",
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
        raise ResearchExecutionPlanError(
            "PROJECT_LIFECYCLE_INVALID",
            "The project workspace is outside the canonical channel workspace.",
            500,
        ) from exc
    bootstrap_path = (
        project_dir / channel_project_bootstrap.MANIFEST_FILENAME
    )
    if not bootstrap_path.is_file():
        raise ResearchExecutionPlanError(
            "BOOTSTRAPPED_PROJECT_NOT_FOUND",
            "The project bootstrap manifest was not found.",
            404,
        )
    return {
        "bootstrap": bootstrap,
        "project_dir": project_dir,
        "bootstrap_path": bootstrap_path,
        "bootstrap_sha256": hashlib.sha256(
            bootstrap_path.read_bytes()
        ).hexdigest(),
    }


def _build_workflow(
    bootstrap: dict[str, Any],
    explicit_binding: dict[str, str] | None,
) -> dict[str, Any]:
    if explicit_binding is None:
        return {
            "status": "NOT_BOUND",
            "source": "PROJECT_BOOTSTRAP",
            "binding": None,
            "project_state_unchanged": True,
        }
    return {
        "status": "PROPOSED_BINDING",
        "source": "PLANNING_REQUEST",
        "binding": explicit_binding,
        "project_state_unchanged": True,
    }


def _build_dependencies(
    research_objective: str | None,
    explicit_binding: dict[str, str] | None,
) -> list[dict[str, Any]]:
    return [
        {
            "dependency_id": "PROJECT_BOOTSTRAP",
            "status": "READY",
            "required_for_execution": True,
        },
        {
            "dependency_id": "RESEARCH_OBJECTIVE_APPROVED",
            "status": "READY" if research_objective else "MISSING",
            "required_for_execution": True,
        },
        {
            "dependency_id": "PROJECT_WORKFLOW_BOUND",
            "status": (
                "PROPOSED_NOT_APPLIED"
                if explicit_binding is not None
                else "MISSING"
            ),
            "required_for_execution": True,
        },
        {
            "dependency_id": "EXTERNAL_YOUTUBE_IDENTITY",
            "status": "NOT_REQUIRED",
            "required_for_execution": False,
        },
        {
            "dependency_id": "EXECUTION_AUTHORIZED",
            "status": "MISSING",
            "required_for_execution": True,
        },
    ]


def _build_readiness(
    bootstrap: dict[str, Any],
    research_objective: str | None,
    explicit_binding: dict[str, str] | None,
) -> dict[str, Any]:
    blockers = []
    if research_objective is None:
        blockers.append(
            {
                "code": "RESEARCH_OBJECTIVE_REQUIRED",
                "message": "An approved research objective is required before execution.",
            }
        )
    if explicit_binding is None:
        blockers.append(
            {
                "code": "WORKFLOW_BINDING_REQUIRED",
                "message": "A workflow must be selected explicitly before execution.",
            }
        )
    else:
        blockers.append(
            {
                "code": "WORKFLOW_BINDING_NOT_APPLIED",
                "message": "The proposed workflow is not bound to the project.",
            }
        )
    blockers.append(
        {
            "code": "EXECUTION_AUTHORIZATION_REQUIRED",
            "message": "Creating a plan does not authorize research execution.",
        }
    )
    diagnostics = [
        {
            "code": "PROJECT_RESEARCH_NOT_STARTED",
            "severity": "INFO",
            "message": "Project research state remains NOT_STARTED.",
        },
        {
            "code": (
                "YOUTUBE_IDENTITY_ABSENT"
                if bootstrap["external_youtube_identity"]["status"] == "ABSENT"
                else "YOUTUBE_IDENTITY_PRESENT"
            ),
            "severity": "INFO",
            "message": "External YouTube identity does not gate research planning.",
        },
    ]
    return {
        "status": READINESS_STATE,
        "execution_ready": False,
        "blockers": blockers,
        "diagnostics": diagnostics,
    }


def _plan_material(plan: dict[str, Any]) -> dict[str, Any]:
    return {
        key: deepcopy(value)
        for key, value in plan.items()
        if key not in {"plan_fingerprint", "created_at", "updated_at"}
    }


def _fingerprint(material: dict[str, Any]) -> str:
    payload = json.dumps(
        material,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def validate_research_execution_plan(
    plan: Any,
    *,
    expected_channel_id: str | None = None,
    expected_project_id: str | None = None,
) -> dict[str, Any]:
    if not isinstance(plan, dict) or set(plan) != PLAN_FIELDS:
        raise _schema_error("Research execution plan has an invalid shape.")
    if plan["schema_name"] != SCHEMA_NAME or plan["schema_version"] != SCHEMA_VERSION:
        raise _schema_error("Research execution plan contract version is unsupported.")
    channel_id = _require_text(
        plan["channel_id"],
        "channel_id",
        maximum=128,
        stored=True,
    )
    project_id = _require_text(
        plan["project_id"],
        "project_id",
        maximum=128,
        stored=True,
    )
    try:
        channel_workspace.validate_channel_slug(channel_id)
        channel_workspace.validate_channel_slug(project_id)
    except channel_workspace.ChannelWorkspaceError as exc:
        raise _schema_error("Stored plan identity is invalid.") from exc
    if expected_channel_id and channel_id != expected_channel_id:
        raise _schema_error("Stored plan channel identity does not match its request.")
    if expected_project_id and project_id != expected_project_id:
        raise _schema_error("Stored plan project identity does not match its workspace.")
    _require_text(
        plan["display_title"],
        "display_title",
        maximum=160,
        stored=True,
    )
    if plan["plan_state"] != PLAN_STATE:
        raise _schema_error("Stored plan state is invalid.")
    lineage = plan["lineage"]
    if not isinstance(lineage, dict) or set(lineage) != {
        "channel_profile",
        "project_bootstrap",
    }:
        raise _schema_error("Stored plan lineage is invalid.")
    profile_lineage = lineage["channel_profile"]
    profile_lineage_fields = {
        "channel_id",
        "channel_slug",
        "lifecycle_state",
        "profile_projection",
        "profile_schema_name",
        "profile_schema_version",
        "profile_source_ref",
        "profile_source_sha256",
        "profile_updated_at",
    }
    if (
        not isinstance(profile_lineage, dict)
        or set(profile_lineage) != profile_lineage_fields
    ):
        raise _schema_error("Stored Channel Profile lineage is invalid.")
    if (
        profile_lineage["channel_id"] != channel_id
        or profile_lineage["lifecycle_state"]
        not in channel_project_bootstrap.ALLOWED_PROFILE_STATES
        or profile_lineage["profile_projection"]
        not in {"PERSISTED_LIFECYCLE_PROFILE", "LEGACY_BOUND_PROFILE"}
    ):
        raise _schema_error("Stored Channel Profile lineage identity is invalid.")
    try:
        channel_workspace.validate_channel_slug(
            profile_lineage["channel_slug"]
        )
    except channel_workspace.ChannelWorkspaceError as exc:
        raise _schema_error("Stored Channel Profile slug is invalid.") from exc
    profile_source_ref = profile_lineage["profile_source_ref"]
    if (
        not isinstance(profile_source_ref, str)
        or Path(profile_source_ref).is_absolute()
        or "\\" in profile_source_ref
        or ".." in Path(profile_source_ref).parts
    ):
        raise _schema_error("Stored Channel Profile source reference is not portable.")
    _require_sha256(
        profile_lineage["profile_source_sha256"],
        "lineage.channel_profile.profile_source_sha256",
        stored=True,
    )
    _require_timestamp(
        profile_lineage["profile_updated_at"],
        "lineage.channel_profile.profile_updated_at",
    )
    bootstrap_lineage = lineage["project_bootstrap"]
    if not isinstance(bootstrap_lineage, dict) or set(bootstrap_lineage) != {
        "schema_name",
        "schema_version",
        "project_id",
        "manifest_ref",
        "manifest_sha256",
        "created_at",
    }:
        raise _schema_error("Stored project bootstrap lineage is invalid.")
    if (
        bootstrap_lineage["schema_name"] != channel_project_bootstrap.SCHEMA_NAME
        or bootstrap_lineage["schema_version"]
        != channel_project_bootstrap.SCHEMA_VERSION
        or bootstrap_lineage["project_id"] != project_id
    ):
        raise _schema_error("Stored project bootstrap contract identity is invalid.")
    _require_sha256(
        bootstrap_lineage["manifest_sha256"],
        "lineage.project_bootstrap.manifest_sha256",
        stored=True,
    )
    manifest_ref = bootstrap_lineage["manifest_ref"]
    if (
        not isinstance(manifest_ref, str)
        or Path(manifest_ref).is_absolute()
        or "\\" in manifest_ref
        or ".." in Path(manifest_ref).parts
    ):
        raise _schema_error("Stored project bootstrap reference is not portable.")
    _require_timestamp(
        bootstrap_lineage["created_at"],
        "lineage.project_bootstrap.created_at",
    )
    request = plan["planning_request"]
    if not isinstance(request, dict) or set(request) != {
        "decision",
        "requested_by",
        "request_reference",
    }:
        raise _schema_error("Stored planning request is invalid.")
    if request["decision"] != PLANNING_DECISION:
        raise _schema_error("Stored planning decision is invalid.")
    _require_text(
        request["requested_by"],
        "planning_request.requested_by",
        maximum=120,
        stored=True,
    )
    _require_text(
        request["request_reference"],
        "planning_request.request_reference",
        maximum=256,
        stored=True,
    )
    if plan["research_objective"] is not None:
        _require_text(
            plan["research_objective"],
            "research_objective",
            maximum=2000,
            stored=True,
        )
    if plan["proposed_execution_stages"] != PROPOSED_EXECUTION_STAGES:
        raise _schema_error("Stored proposed execution stages are invalid.")
    workflow = plan["workflow"]
    if (
        not isinstance(workflow, dict)
        or set(workflow) != {
            "status",
            "source",
            "binding",
            "project_state_unchanged",
        }
        or workflow["status"] not in {"NOT_BOUND", "PROPOSED_BINDING"}
        or workflow["project_state_unchanged"] is not True
    ):
        raise _schema_error("Stored workflow planning state is invalid.")
    if workflow["status"] == "NOT_BOUND":
        if workflow["source"] != "PROJECT_BOOTSTRAP" or workflow["binding"] is not None:
            raise _schema_error("Stored deferred workflow state is invalid.")
    else:
        binding = workflow["binding"]
        if (
            workflow["source"] != "PLANNING_REQUEST"
            or not isinstance(binding, dict)
            or set(binding)
            != {
                "workflow_profile_id",
                "workflow_version",
                "workflow_definition_sha256",
            }
        ):
            raise _schema_error("Stored proposed workflow binding is invalid.")
        _require_sha256(
            binding["workflow_definition_sha256"],
            "workflow.binding.workflow_definition_sha256",
            stored=True,
        )
    if plan["external_youtube_identity"] not in (
        {"status": "ABSENT"},
        {"status": "BOUND"},
    ):
        raise _schema_error("Stored external identity state is invalid.")
    explicit_binding = (
        workflow["binding"]
        if workflow["status"] == "PROPOSED_BINDING"
        else None
    )
    if plan["dependencies"] != _build_dependencies(
        plan["research_objective"],
        explicit_binding,
    ):
        raise _schema_error("Stored execution dependencies are invalid.")
    expected_readiness = _build_readiness(
        {"external_youtube_identity": plan["external_youtube_identity"]},
        plan["research_objective"],
        explicit_binding,
    )
    if plan["readiness"] != expected_readiness:
        raise _schema_error("Stored readiness state is invalid.")
    if plan["research"] != {"status": "NOT_STARTED", "started_at": None}:
        raise _schema_error("Stored project research state is invalid.")
    if plan["execution_authorization"] != {
        "status": EXECUTION_AUTHORIZATION_STATE,
        "authorized_at": None,
        "authorization_reference": None,
    }:
        raise _schema_error("Stored execution authorization boundary is invalid.")
    plan_fingerprint = _require_sha256(
        plan["plan_fingerprint"],
        "plan_fingerprint",
        stored=True,
    )
    if plan_fingerprint != _fingerprint(_plan_material(plan)):
        raise _schema_error("Stored plan fingerprint does not match plan material.")
    _require_timestamp(plan["created_at"], "created_at")
    _require_timestamp(plan["updated_at"], "updated_at")
    return plan


def load_research_execution_plan(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ResearchExecutionPlanError(
            "RESEARCH_PLAN_STORAGE_INVALID",
            "Research execution plan could not be read.",
            500,
        ) from exc
    return validate_research_execution_plan(
        payload,
        expected_project_id=path.parent.name,
    )


def _write_staged_plan(path: Path, plan: dict[str, Any]) -> None:
    payload = json.dumps(plan, indent=2, ensure_ascii=False) + "\n"
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    validate_research_execution_plan(
        json.loads(path.read_text(encoding="utf-8")),
        expected_channel_id=plan["channel_id"],
        expected_project_id=plan["project_id"],
    )


def _publish_plan(staged_path: Path, plan_path: Path) -> None:
    os.replace(staged_path, plan_path)


def create_research_execution_plan(
    root: Path | str,
    channel_id: str,
    project_id: str,
    command: dict[str, Any],
    *,
    now_iso: str | None = None,
) -> dict[str, Any]:
    with _PLAN_WRITE_LOCK:
        resolved_root = Path(root).resolve()
        resolved = _resolve_project(
            resolved_root,
            channel_id,
            project_id,
        )
        normalized = _normalize_command(resolved_root, command)
        if (
            normalized["expected_bootstrap_sha256"]
            != resolved["bootstrap_sha256"]
        ):
            raise ResearchExecutionPlanError(
                "STALE_PROJECT_BOOTSTRAP",
                "The project bootstrap fingerprint has changed.",
                409,
            )
        bootstrap = resolved["bootstrap"]
        workflow = _build_workflow(
            bootstrap,
            normalized["workflow_binding"],
        )
        timestamp = now_iso or utc_now_iso()
        _require_timestamp(timestamp, "created_at")
        plan = {
            "schema_name": SCHEMA_NAME,
            "schema_version": SCHEMA_VERSION,
            "channel_id": bootstrap["channel_profile_lineage"]["channel_id"],
            "project_id": bootstrap["project_id"],
            "display_title": bootstrap["display_title"],
            "plan_state": PLAN_STATE,
            "lineage": {
                "channel_profile": deepcopy(
                    bootstrap["channel_profile_lineage"]
                ),
                "project_bootstrap": {
                    "schema_name": bootstrap["schema_name"],
                    "schema_version": bootstrap["schema_version"],
                    "project_id": bootstrap["project_id"],
                    "manifest_ref": (
                        f"{bootstrap['workspace_path']}/"
                        f"{channel_project_bootstrap.MANIFEST_FILENAME}"
                    ),
                    "manifest_sha256": resolved["bootstrap_sha256"],
                    "created_at": bootstrap["created_at"],
                },
            },
            "planning_request": normalized["planning_request"],
            "research_objective": normalized["research_objective"],
            "proposed_execution_stages": deepcopy(
                PROPOSED_EXECUTION_STAGES
            ),
            "dependencies": _build_dependencies(
                normalized["research_objective"],
                normalized["workflow_binding"],
            ),
            "readiness": _build_readiness(
                bootstrap,
                normalized["research_objective"],
                normalized["workflow_binding"],
            ),
            "workflow": workflow,
            "external_youtube_identity": deepcopy(
                bootstrap["external_youtube_identity"]
            ),
            "research": deepcopy(bootstrap["research"]),
            "execution_authorization": {
                "status": EXECUTION_AUTHORIZATION_STATE,
                "authorized_at": None,
                "authorization_reference": None,
            },
            "plan_fingerprint": "",
            "created_at": timestamp,
            "updated_at": timestamp,
        }
        plan["plan_fingerprint"] = _fingerprint(_plan_material(plan))
        validate_research_execution_plan(
            plan,
            expected_channel_id=channel_id,
            expected_project_id=project_id,
        )
        plan_path = resolved["project_dir"] / PLAN_FILENAME
        if plan_path.exists():
            existing = load_research_execution_plan(plan_path)
            if _plan_material(existing) == _plan_material(plan):
                return existing
            raise ResearchExecutionPlanError(
                "RESEARCH_PLAN_CONFLICT",
                "A conflicting Research Execution Plan already exists.",
                409,
            )
        fd, temp_name = tempfile.mkstemp(
            prefix=f".{PLAN_FILENAME}.",
            suffix=".tmp",
            dir=str(resolved["project_dir"]),
        )
        os.close(fd)
        staged_path = Path(temp_name)
        try:
            _write_staged_plan(staged_path, plan)
            current_bootstrap_sha256 = hashlib.sha256(
                resolved["bootstrap_path"].read_bytes()
            ).hexdigest()
            if current_bootstrap_sha256 != resolved["bootstrap_sha256"]:
                raise ResearchExecutionPlanError(
                    "STALE_PROJECT_BOOTSTRAP",
                    "The project bootstrap changed during planning.",
                    409,
                )
            if plan_path.exists():
                raise ResearchExecutionPlanError(
                    "RESEARCH_PLAN_CONFLICT",
                    "A Research Execution Plan appeared during planning.",
                    409,
                )
            _publish_plan(staged_path, plan_path)
        except ResearchExecutionPlanError:
            raise
        except Exception as exc:
            raise ResearchExecutionPlanError(
                "RESEARCH_PLAN_WRITE_FAILED",
                "Research Execution Plan could not be published atomically.",
                500,
            ) from exc
        finally:
            try:
                staged_path.unlink()
            except FileNotFoundError:
                pass
        return load_research_execution_plan(plan_path)


def propose_workflow_binding(
    root: Path | str,
    channel_id: str,
    project_id: str,
    workflow_binding: dict[str, Any],
    *,
    source_reference: str,
    now_iso: str | None = None,
) -> dict[str, Any]:
    with _PLAN_WRITE_LOCK:
        resolved_root = Path(root).resolve()
        resolved = _resolve_project(resolved_root, channel_id, project_id)
        normalized_binding = _normalize_workflow_binding(resolved_root, workflow_binding)
        if normalized_binding is None:
            raise _command_error("A workflow binding is required.")
        normalized_reference = _require_text(
            source_reference,
            "planning_request.request_reference",
            maximum=256,
        )
        plan_path = resolved["project_dir"] / PLAN_FILENAME
        if not plan_path.exists():
            raise ResearchExecutionPlanError(
                "RESEARCH_PLAN_NOT_FOUND",
                "The Research Execution Plan was not found.",
                404,
            )
        current = load_research_execution_plan(plan_path)
        current_workflow = current["workflow"]
        if current_workflow["status"] == "PROPOSED_BINDING":
            if (
                current_workflow["binding"] == normalized_binding
                and current["planning_request"]["request_reference"] == normalized_reference
            ):
                return current
            raise ResearchExecutionPlanError(
                "RESEARCH_PLAN_WORKFLOW_CONFLICT",
                "A different Content Workflow binding is already recorded for this Research Brief.",
                409,
            )
        if current_workflow["status"] != "NOT_BOUND":
            raise ResearchExecutionPlanError(
                "RESEARCH_PLAN_WORKFLOW_CONFLICT",
                "The Research Execution Plan is not at the deferred workflow boundary.",
                409,
            )
        updated = deepcopy(current)
        updated["planning_request"]["request_reference"] = normalized_reference
        updated["workflow"] = _build_workflow(resolved["bootstrap"], normalized_binding)
        updated["dependencies"] = _build_dependencies(
            updated["research_objective"],
            normalized_binding,
        )
        updated["readiness"] = _build_readiness(
            resolved["bootstrap"],
            updated["research_objective"],
            normalized_binding,
        )
        updated_at = now_iso or utc_now_iso()
        _require_timestamp(updated_at, "updated_at")
        updated["updated_at"] = updated_at
        updated["plan_fingerprint"] = _fingerprint(_plan_material(updated))
        validate_research_execution_plan(
            updated,
            expected_channel_id=channel_id,
            expected_project_id=project_id,
        )

        original_bytes = plan_path.read_bytes()
        fd, temp_name = tempfile.mkstemp(
            prefix=f".{PLAN_FILENAME}.",
            suffix=".tmp",
            dir=str(plan_path.parent),
        )
        os.close(fd)
        staged_path = Path(temp_name)
        try:
            _write_staged_plan(staged_path, updated)
            if not plan_path.exists() or plan_path.read_bytes() != original_bytes:
                raise ResearchExecutionPlanError(
                    "RESEARCH_PLAN_CONFLICT",
                    "The Research Execution Plan changed during workflow binding.",
                    409,
                )
            _publish_plan(staged_path, plan_path)
        except ResearchExecutionPlanError:
            raise
        except Exception as exc:
            raise ResearchExecutionPlanError(
                "RESEARCH_PLAN_WRITE_FAILED",
                "The Content Workflow binding could not be published atomically.",
                500,
            ) from exc
        finally:
            try:
                staged_path.unlink()
            except FileNotFoundError:
                pass
        return load_research_execution_plan(plan_path)


def get_research_execution_plan(
    root: Path | str,
    channel_id: str,
    project_id: str,
) -> dict[str, Any] | None:
    resolved = _resolve_project(
        Path(root).resolve(),
        channel_id,
        project_id,
    )
    plan_path = resolved["project_dir"] / PLAN_FILENAME
    if not plan_path.exists():
        return None
    plan = load_research_execution_plan(plan_path)
    validate_research_execution_plan(
        plan,
        expected_channel_id=channel_id,
        expected_project_id=project_id,
    )
    return plan


def build_research_plan_summaries(
    root: Path | str,
    channel_id: str,
) -> list[dict[str, Any]]:
    resolved_root = Path(root).resolve()
    summaries = []
    for bootstrap in channel_project_bootstrap.list_project_bootstraps(
        resolved_root,
        channel_id,
    ):
        project_dir = resolved_root / bootstrap["workspace_path"]
        bootstrap_path = (
            project_dir / channel_project_bootstrap.MANIFEST_FILENAME
        )
        plan_path = project_dir / PLAN_FILENAME
        summaries.append(
            {
                "project_id": bootstrap["project_id"],
                "bootstrap_manifest_sha256": hashlib.sha256(
                    bootstrap_path.read_bytes()
                ).hexdigest(),
                "plan": None,
            }
        )
        if plan_path.exists():
            plan = load_research_execution_plan(plan_path)
            validate_research_execution_plan(
                plan,
                expected_channel_id=channel_id,
                expected_project_id=bootstrap["project_id"],
            )
            summaries[-1]["plan"] = plan
    return summaries
