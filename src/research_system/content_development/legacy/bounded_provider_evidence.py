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
from typing import Any, Mapping
from urllib.parse import parse_qsl, urlsplit, urlunsplit

from ..providers import gemini_grounded_search
from ..workspace.legacy_adapter import ensure_workflow_assets
from . import bounded_research_foundation, channel_project_bootstrap, channel_workflow


WORKFLOW_PROFILE_ID = "historical_evidence_acquisition_gemini"
WORKFLOW_VERSION = "1"
WORKFLOW_DEFINITION_SHA256 = (
    "F884C108A5B0072CBCDFB91B06A3D52B74DD878429F8606810A96DCBB2461BFC"
)
STAGE_ID = "acquire_historical_mechanism_evidence"
QUESTION_SCOPE = gemini_grounded_search.QUESTION_SCOPE
PROVIDER_ID = gemini_grounded_search.PROVIDER_ID
MODEL_ID = gemini_grounded_search.MODEL_ID
AUTHORIZATION_DECISION = "AUTHORIZE_BOUNDED_PROVIDER_EVIDENCE_ACQUISITION"
ARTIFACT_SCHEMA_NAME = "historical-mechanism-evidence-artifact"
EXECUTION_SCHEMA_NAME = "bounded-provider-evidence-execution"
RECOVERY_SCHEMA_NAME = "bounded-provider-evidence-recovery"
SCHEMA_VERSION = "1.0.0"
RUN_DIRECTORY = "research/provider_evidence_v1"
ARTIFACT_FILENAME = "historical_mechanisms.json"
EXECUTION_FILENAME = "execution.json"
RECOVERY_FILENAME = ".provider_evidence_v1.request.json"
ARTIFACT_RELATIVE_PATH = f"{RUN_DIRECTORY}/{ARTIFACT_FILENAME}"
COMMAND_FIELDS = {
    "source_artifact_fingerprint",
    "question_scope",
    "workflow_binding",
    "stage_id",
    "provider",
    "model",
    "request_limit",
    "source_item_limit",
    "stop_after_stage",
    "production_package",
    "authorization",
}
_EXECUTION_LOCK = threading.RLock()


class BoundedProviderEvidenceError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _error(code: str, message: str, status: int = 400) -> BoundedProviderEvidenceError:
    return BoundedProviderEvidenceError(code, message, status)


def _fingerprint(value: Any) -> str:
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _require_text(value: Any, field: str, *, maximum: int = 512) -> str:
    if not isinstance(value, str) or not value.strip():
        raise _error("INVALID_PROVIDER_EVIDENCE_COMMAND", f"{field} is required.")
    normalized = value.strip()
    if len(normalized) > maximum:
        raise _error(
            "INVALID_PROVIDER_EVIDENCE_COMMAND",
            f"{field} exceeds {maximum} characters.",
        )
    return normalized


def _require_sha256(value: Any, field: str) -> str:
    normalized = _require_text(value, field, maximum=64).lower()
    if len(normalized) != 64:
        raise _error(
            "INVALID_PROVIDER_EVIDENCE_COMMAND",
            f"{field} must be a SHA-256 fingerprint.",
        )
    try:
        int(normalized, 16)
    except ValueError as exc:
        raise _error(
            "INVALID_PROVIDER_EVIDENCE_COMMAND",
            f"{field} must be a SHA-256 fingerprint.",
        ) from exc
    return normalized


def _validate_timestamp(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value:
        raise _error(
            "PROVIDER_EVIDENCE_SCHEMA_INVALID",
            f"{field} must be a timezone-aware timestamp.",
            500,
        )
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise _error(
            "PROVIDER_EVIDENCE_SCHEMA_INVALID",
            f"{field} must be a timezone-aware timestamp.",
            500,
        ) from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise _error(
            "PROVIDER_EVIDENCE_SCHEMA_INVALID",
            f"{field} must be a timezone-aware timestamp.",
            500,
        )
    return value


def _normalize_command(command: Any) -> dict[str, Any]:
    if not isinstance(command, dict) or set(command) != COMMAND_FIELDS:
        raise _error(
            "INVALID_PROVIDER_EVIDENCE_COMMAND",
            "The command must contain only the complete bounded provider fields.",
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
            "A complete explicit workflow identity, version, and SHA is required.",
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
            "UNSUPPORTED_PROVIDER_EVIDENCE_STAGE",
            f"The only supported stage is {STAGE_ID}.",
            409,
        )
    question_scope = _require_text(
        command["question_scope"],
        "question_scope",
        maximum=128,
    )
    if question_scope != QUESTION_SCOPE:
        raise _error(
            "UNSUPPORTED_RESEARCH_QUESTION",
            f"The stage accepts only {QUESTION_SCOPE}.",
            409,
        )
    provider = _require_text(command["provider"], "provider", maximum=128)
    model = _require_text(command["model"], "model", maximum=128)
    if provider != PROVIDER_ID or model != MODEL_ID:
        raise _error(
            "EXPLICIT_PROVIDER_MODEL_MISMATCH",
            f"The stage requires provider={PROVIDER_ID} and model={MODEL_ID}.",
            409,
        )
    request_limit = command["request_limit"]
    if isinstance(request_limit, bool) or not isinstance(request_limit, int):
        raise _error(
            "INVALID_PROVIDER_EVIDENCE_COMMAND",
            "request_limit must be the integer 1.",
        )
    if request_limit != 1:
        raise _error(
            "PROVIDER_REQUEST_LIMIT_REQUIRED",
            "request_limit must equal 1.",
            409,
        )
    source_item_limit = command["source_item_limit"]
    if (
        isinstance(source_item_limit, bool)
        or not isinstance(source_item_limit, int)
        or not 1 <= source_item_limit <= 10
    ):
        raise _error(
            "SOURCE_ITEM_LIMIT_INVALID",
            "source_item_limit must be between 1 and 10.",
            409,
        )
    if command["stop_after_stage"] is not True:
        raise _error(
            "STOP_AFTER_STAGE_REQUIRED",
            "stop_after_stage must equal YES.",
            409,
        )
    if command["production_package"] is not False:
        raise _error(
            "PRODUCTION_PACKAGE_NOT_AUTHORIZED",
            "production_package must equal NO.",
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
        maximum=80,
    )
    if decision != AUTHORIZATION_DECISION:
        raise _error(
            "OWNER_AUTHORIZATION_REQUIRED",
            f"authorization.decision must be {AUTHORIZATION_DECISION}.",
            403,
        )
    return {
        "source_artifact_fingerprint": _require_sha256(
            command["source_artifact_fingerprint"],
            "source_artifact_fingerprint",
        ),
        "question_scope": question_scope,
        "workflow_binding": normalized_binding,
        "stage_id": stage_id,
        "provider": provider,
        "model": model,
        "request_limit": 1,
        "source_item_limit": source_item_limit,
        "stop_after_stage": True,
        "production_package": False,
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
    }


def _resolve_project(root: Path, channel_id: str, project_id: str) -> dict[str, Any]:
    try:
        resolved = bounded_research_foundation._resolve_project(
            root,
            channel_id,
            project_id,
        )
    except bounded_research_foundation.BoundedResearchFoundationError as exc:
        raise _error("PROJECT_LIFECYCLE_INVALID", exc.message, exc.status) from exc
    bootstrap = resolved["bootstrap"]
    if bootstrap["external_youtube_identity"] != {"status": "ABSENT"}:
        raise _error(
            "PROJECT_LIFECYCLE_INVALID",
            "External YouTube identity must remain absent.",
            409,
        )
    if bootstrap["workflow"]["status"] != channel_project_bootstrap.PROJECT_WORKFLOW_STATE:
        raise _error(
            "PROJECT_LIFECYCLE_INVALID",
            "Project workflow must remain NOT_BOUND.",
            409,
        )
    return resolved


def _load_source(
    root: Path,
    resolved: dict[str, Any],
    expected_fingerprint: str,
) -> dict[str, Any]:
    try:
        source = bounded_research_foundation.get_bounded_research_foundation(
            root,
            resolved["channel_id"],
            resolved["project_id"],
        )
    except bounded_research_foundation.BoundedResearchFoundationError as exc:
        raise _error("SOURCE_RESEARCH_FOUNDATION_INVALID", exc.message, exc.status) from exc
    if source is None:
        raise _error(
            "SOURCE_RESEARCH_FOUNDATION_NOT_FOUND",
            "The Research Foundation artifact was not found.",
            404,
        )
    artifact = source["artifact"]
    if artifact["artifact_fingerprint"] != expected_fingerprint:
        raise _error(
            "STALE_SOURCE_ARTIFACT",
            "The expected Research Foundation fingerprint does not match.",
            409,
        )
    question = next(
        (
            item
            for item in artifact["bounded_research_questions"]
            if item.get("question_id") == QUESTION_SCOPE
        ),
        None,
    )
    if question is None:
        raise _error(
            "SOURCE_RESEARCH_QUESTION_NOT_FOUND",
            "The authorized historical-mechanisms question is absent from the source artifact.",
            409,
        )
    return source


def _verify_workflow(root: Path, binding: dict[str, str]) -> dict[str, Any]:
    if binding != {
        "workflow_profile_id": WORKFLOW_PROFILE_ID,
        "workflow_version": WORKFLOW_VERSION,
        "workflow_definition_sha256": WORKFLOW_DEFINITION_SHA256,
    }:
        raise _error(
            "UNSUPPORTED_PROVIDER_EVIDENCE_WORKFLOW",
            "The stage accepts only the explicit Gemini historical-evidence workflow.",
            409,
        )
    try:
        ensure_workflow_assets(root)
        registry = channel_workflow.load_workflow_registry(root)
        version = registry["workflows"][WORKFLOW_PROFILE_ID]["versions"][WORKFLOW_VERSION]
        if (
            version["status"] != "ACTIVE"
            or version["definition_sha256"] != WORKFLOW_DEFINITION_SHA256
        ):
            raise _error(
                "WORKFLOW_BINDING_INVALID",
                "The explicit workflow registry entry is not active and exact.",
                409,
            )
        definition = channel_workflow.load_workflow_definition(
            root,
            WORKFLOW_PROFILE_ID,
            WORKFLOW_VERSION,
        )
    except (KeyError, ValueError) as exc:
        raise _error("WORKFLOW_BINDING_INVALID", "The explicit workflow is unavailable.", 409) from exc
    except channel_workflow.ChannelWorkflowError as exc:
        raise _error("WORKFLOW_BINDING_INVALID", exc.message, exc.status) from exc
    if len(definition["steps"]) != 1:
        raise _error(
            "WORKFLOW_DEFINITION_INVALID",
            "The provider workflow must contain exactly one stage.",
            409,
        )
    step = definition["steps"][0]
    if (
        step["step_id"] != STAGE_ID
        or step["required_model"] != MODEL_ID
        or step["output_artifact_ids"] != ["historical_mechanism_evidence"]
    ):
        raise _error(
            "WORKFLOW_DEFINITION_INVALID",
            "The provider workflow stage contract is not supported.",
            409,
        )
    artifact = next(
        item
        for item in definition["artifacts"]
        if item["artifact_id"] == "historical_mechanism_evidence"
    )
    if artifact["relative_path"] != ARTIFACT_RELATIVE_PATH:
        raise _error(
            "WORKFLOW_DEFINITION_INVALID",
            "The provider evidence output path is not canonical.",
            409,
        )
    return definition


def _canonical_url(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip() or len(value) > 2048:
        return None
    try:
        parts = urlsplit(value.strip())
    except ValueError:
        return None
    if (
        parts.scheme.lower() not in {"http", "https"}
        or not parts.netloc
        or parts.username is not None
        or parts.password is not None
    ):
        return None
    secret_query_names = {
        "key",
        "apikey",
        "api_key",
        "access_token",
        "token",
        "authorization",
    }
    if any(name.lower() in secret_query_names for name, _ in parse_qsl(parts.query)):
        return None
    try:
        hostname = parts.hostname.lower() if parts.hostname else ""
        port = f":{parts.port}" if parts.port is not None else ""
    except ValueError:
        return None
    if not hostname:
        return None
    return urlunsplit(
        (
            parts.scheme.lower(),
            hostname + port,
            parts.path or "/",
            parts.query,
            "",
        )
    )


def _optional_text(value: Any, *, maximum: int) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        return None
    normalized = " ".join(value.split())
    return normalized[:maximum] if normalized else None


def _required_provider_text(value: Any, *, maximum: int) -> str | None:
    return _optional_text(value, maximum=maximum)


def _rejection(
    reason_code: str,
    finding: Any,
    *,
    source_url: str | None = None,
) -> dict[str, Any]:
    return {
        "status": "NOT_PROVEN",
        "reason_code": reason_code,
        "finding": _optional_text(finding, maximum=1000) or "Provider finding rejected.",
        "source_url": source_url,
    }


def _structure_evidence(
    response: gemini_grounded_search.ProviderResponse,
    *,
    source_item_limit: int,
    retrieved_at: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, str]]]:
    payload = response.structured_payload
    items = payload.get("evidence_items")
    unsupported = payload.get("unsupported_findings")
    gaps = payload.get("unresolved_gaps")
    if not isinstance(items, list) or not isinstance(unsupported, list) or not isinstance(gaps, list):
        raise _error(
            "PROVIDER_RESPONSE_INVALID",
            "Provider response is missing required structured arrays.",
            502,
        )
    grounded_urls = {
        normalized
        for source in response.grounded_sources
        if (normalized := _canonical_url(source.get("url"))) is not None
    }
    accepted: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            rejected.append(_rejection("MALFORMED_ITEM", None))
            continue
        finding = item.get("supported_finding")
        url = _canonical_url(item.get("source_url"))
        if item.get("source_url") in (None, ""):
            rejected.append(_rejection("UNSOURCED", finding))
            continue
        if url is None:
            rejected.append(_rejection("MALFORMED_OR_SECRET_BEARING_URL", finding))
            continue
        if url in seen:
            rejected.append(_rejection("DUPLICATE_SOURCE", finding, source_url=url))
            continue
        seen.add(url)
        if item.get("question_scope") != QUESTION_SCOPE:
            rejected.append(_rejection("OUT_OF_SCOPE", finding, source_url=url))
            continue
        if url not in grounded_urls:
            rejected.append(_rejection("UNGROUNDED_SOURCE", finding, source_url=url))
            continue
        if (
            item.get("support_status") != "SUPPORTED_BY_SOURCE"
            or item.get("claim_classification") != "DOCUMENTED_MECHANISM"
        ):
            rejected.append(_rejection("UNSUPPORTED_CLAIM", finding, source_url=url))
            continue
        required = {
            "source_title": _required_provider_text(item.get("source_title"), maximum=500),
            "source_type": _required_provider_text(item.get("source_type"), maximum=120),
            "supported_finding": _required_provider_text(finding, maximum=1500),
            "confidence_or_limitation": _required_provider_text(
                item.get("confidence_or_limitation"),
                maximum=800,
            ),
        }
        if any(value is None for value in required.values()):
            rejected.append(_rejection("MALFORMED_ITEM", finding, source_url=url))
            continue
        if len(accepted) >= source_item_limit:
            rejected.append(_rejection("SOURCE_ITEM_LIMIT", finding, source_url=url))
            continue
        accepted.append(
            {
                "source_url": url,
                "source_title": required["source_title"],
                "publisher": _optional_text(item.get("publisher"), maximum=300),
                "publication_date": _optional_text(
                    item.get("publication_date"),
                    maximum=64,
                ),
                "retrieved_at": retrieved_at,
                "source_type": required["source_type"],
                "supported_finding": required["supported_finding"],
                "question_scope": QUESTION_SCOPE,
                "confidence_or_limitation": required["confidence_or_limitation"],
                "provider_citation_id": _optional_text(
                    item.get("citation_id"),
                    maximum=256,
                ),
                "support_status": "SUPPORTED_BY_SOURCE",
                "claim_classification": "DOCUMENTED_MECHANISM",
            }
        )
    for item in unsupported:
        if isinstance(item, dict):
            reason = _optional_text(item.get("reason"), maximum=500)
            rejected.append(
                _rejection(
                    "PROVIDER_MARKED_UNSUPPORTED",
                    (
                        f"{_optional_text(item.get('finding'), maximum=1000) or 'Unsupported finding.'} "
                        f"Limitation: {reason}"
                        if reason
                        else item.get("finding")
                    ),
                )
            )
        else:
            rejected.append(_rejection("PROVIDER_MARKED_UNSUPPORTED", item))
    unresolved: list[dict[str, str]] = []
    for item in gaps:
        if not isinstance(item, dict):
            continue
        gap = _optional_text(item.get("gap"), maximum=500)
        reason = _optional_text(item.get("reason"), maximum=800)
        if gap and reason:
            unresolved.append({"status": "NOT_PROVEN", "gap": gap, "reason": reason})
    if not accepted:
        unresolved.append(
            {
                "status": "NOT_PROVEN",
                "gap": "historical_mechanism_evidence",
                "reason": "No grounded structured source item passed the acceptance boundary.",
            }
        )
    return accepted, rejected, unresolved


def _artifact_material(artifact: dict[str, Any]) -> dict[str, Any]:
    material = deepcopy(artifact)
    material.pop("artifact_fingerprint", None)
    material.pop("created_at", None)
    material.pop("completed_at", None)
    for item in material.get("evidence_items", []):
        item.pop("retrieved_at", None)
    authorization = material.get("authorization_lineage")
    if isinstance(authorization, dict):
        authorization.pop("authorized_at", None)
    return material


def _build_artifact(
    *,
    resolved: dict[str, Any],
    source: dict[str, Any],
    command: dict[str, Any],
    response: gemini_grounded_search.ProviderResponse,
    accepted: list[dict[str, Any]],
    rejected: list[dict[str, Any]],
    unresolved: list[dict[str, str]],
    created_at: str,
    completed_at: str,
) -> dict[str, Any]:
    artifact = {
        "schema_name": ARTIFACT_SCHEMA_NAME,
        "schema_version": SCHEMA_VERSION,
        "channel_id": resolved["channel_id"],
        "project_id": resolved["project_id"],
        "profile_lineage": deepcopy(resolved["bootstrap"]["channel_profile_lineage"]),
        "project_lineage": {
            "bootstrap_manifest_sha256": resolved["bootstrap_sha256"],
            "bootstrap_state": resolved["bootstrap"]["bootstrap_state"],
        },
        "source_research_foundation": {
            "artifact_path": bounded_research_foundation.ARTIFACT_RELATIVE_PATH,
            "artifact_fingerprint": source["artifact"]["artifact_fingerprint"],
        },
        "workflow_binding": deepcopy(command["workflow_binding"]),
        "stage_id": STAGE_ID,
        "question_scope": QUESTION_SCOPE,
        "authorization_lineage": {
            **deepcopy(command["authorization"]),
            "authorized_at": created_at,
        },
        "provider": PROVIDER_ID,
        "model": MODEL_ID,
        "request_limit": 1,
        "actual_request_count": 1,
        "source_item_limit": command["source_item_limit"],
        "accepted_item_count": len(accepted),
        "evidence_items": accepted,
        "rejected_or_unsupported_findings": rejected,
        "unresolved_evidence_gaps": unresolved,
        "external_evidence_acquired": bool(accepted),
        "provider_response_sha256": response.response_sha256,
        "provider_response_size_bytes": response.response_size_bytes,
        "stop_after_stage": True,
        "production_package_created": False,
        "created_at": created_at,
        "completed_at": completed_at,
        "artifact_fingerprint": "",
    }
    artifact["artifact_fingerprint"] = _fingerprint(_artifact_material(artifact))
    return artifact


def validate_historical_evidence_artifact(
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
        "profile_lineage",
        "project_lineage",
        "source_research_foundation",
        "workflow_binding",
        "stage_id",
        "question_scope",
        "authorization_lineage",
        "provider",
        "model",
        "request_limit",
        "actual_request_count",
        "source_item_limit",
        "accepted_item_count",
        "evidence_items",
        "rejected_or_unsupported_findings",
        "unresolved_evidence_gaps",
        "external_evidence_acquired",
        "provider_response_sha256",
        "provider_response_size_bytes",
        "stop_after_stage",
        "production_package_created",
        "created_at",
        "completed_at",
        "artifact_fingerprint",
    }
    if not isinstance(artifact, dict) or set(artifact) != required:
        raise _error(
            "PROVIDER_EVIDENCE_SCHEMA_INVALID",
            "Historical evidence artifact has an invalid shape.",
            500,
        )
    if (
        artifact["schema_name"] != ARTIFACT_SCHEMA_NAME
        or artifact["schema_version"] != SCHEMA_VERSION
        or artifact["stage_id"] != STAGE_ID
        or artifact["question_scope"] != QUESTION_SCOPE
        or artifact["provider"] != PROVIDER_ID
        or artifact["model"] != MODEL_ID
        or artifact["request_limit"] != 1
        or artifact["actual_request_count"] != 1
        or artifact["stop_after_stage"] is not True
        or artifact["production_package_created"] is not False
    ):
        raise _error(
            "PROVIDER_EVIDENCE_SCHEMA_INVALID",
            "Historical evidence artifact violates the bounded stage contract.",
            500,
        )
    if expected_channel_id and artifact["channel_id"] != expected_channel_id:
        raise _error("PROVIDER_EVIDENCE_SCHEMA_INVALID", "Artifact channel differs.", 500)
    if expected_project_id and artifact["project_id"] != expected_project_id:
        raise _error("PROVIDER_EVIDENCE_SCHEMA_INVALID", "Artifact project differs.", 500)
    if (
        isinstance(artifact["source_item_limit"], bool)
        or not isinstance(artifact["source_item_limit"], int)
        or not 1 <= artifact["source_item_limit"] <= 10
        or artifact["accepted_item_count"] != len(artifact["evidence_items"])
        or artifact["accepted_item_count"] > artifact["source_item_limit"]
        or artifact["external_evidence_acquired"] is not bool(artifact["evidence_items"])
    ):
        raise _error(
            "PROVIDER_EVIDENCE_SCHEMA_INVALID",
            "Historical evidence counts are inconsistent.",
            500,
        )
    _require_sha256(
        artifact["source_research_foundation"]["artifact_fingerprint"],
        "artifact.source_research_foundation.artifact_fingerprint",
    )
    _require_sha256(
        artifact["provider_response_sha256"],
        "artifact.provider_response_sha256",
    )
    _require_sha256(artifact["artifact_fingerprint"], "artifact.artifact_fingerprint")
    _validate_timestamp(artifact["created_at"], "artifact.created_at")
    _validate_timestamp(artifact["completed_at"], "artifact.completed_at")
    for item in artifact["evidence_items"]:
        if (
            not isinstance(item, dict)
            or item.get("question_scope") != QUESTION_SCOPE
            or item.get("support_status") != "SUPPORTED_BY_SOURCE"
            or item.get("claim_classification") != "DOCUMENTED_MECHANISM"
            or _canonical_url(item.get("source_url")) != item.get("source_url")
        ):
            raise _error(
                "PROVIDER_EVIDENCE_SCHEMA_INVALID",
                "An accepted evidence item violates the source boundary.",
                500,
            )
        _validate_timestamp(item.get("retrieved_at"), "artifact.evidence_items.retrieved_at")
    if any(
        not isinstance(item, dict) or item.get("status") != "NOT_PROVEN"
        for item in artifact["rejected_or_unsupported_findings"]
    ):
        raise _error(
            "PROVIDER_EVIDENCE_SCHEMA_INVALID",
            "Rejected findings must remain NOT_PROVEN.",
            500,
        )
    if artifact["artifact_fingerprint"] != _fingerprint(_artifact_material(artifact)):
        raise _error(
            "PROVIDER_EVIDENCE_SCHEMA_INVALID",
            "Artifact fingerprint does not match canonical content.",
            500,
        )
    return artifact


def _build_execution(
    *,
    resolved: dict[str, Any],
    command: dict[str, Any],
    artifact: dict[str, Any],
    request_fingerprint: str,
    created_at: str,
    completed_at: str,
) -> dict[str, Any]:
    return {
        "schema_name": EXECUTION_SCHEMA_NAME,
        "schema_version": SCHEMA_VERSION,
        "channel_id": resolved["channel_id"],
        "project_id": resolved["project_id"],
        "source_artifact_fingerprint": command["source_artifact_fingerprint"],
        "workflow_binding": deepcopy(command["workflow_binding"]),
        "stage_id": STAGE_ID,
        "question_scope": QUESTION_SCOPE,
        "authorization": {
            **deepcopy(command["authorization"]),
            "authorized_at": created_at,
        },
        "provider": PROVIDER_ID,
        "model": MODEL_ID,
        "request_limit": 1,
        "provider_requests_performed": 1,
        "source_item_limit": command["source_item_limit"],
        "stop_after_stage": True,
        "execution_state": "COMPLETED",
        "result": {
            "artifact_path": ARTIFACT_RELATIVE_PATH,
            "artifact_fingerprint": artifact["artifact_fingerprint"],
            "accepted_item_count": artifact["accepted_item_count"],
            "completed_stage_count": 1,
            "downstream_stage_count": 0,
            "next_stage_authorized": False,
            "production_package_created": False,
        },
        "request_fingerprint": request_fingerprint,
        "created_at": created_at,
        "updated_at": completed_at,
    }


def validate_execution_record(record: Any) -> dict[str, Any]:
    required = {
        "schema_name",
        "schema_version",
        "channel_id",
        "project_id",
        "source_artifact_fingerprint",
        "workflow_binding",
        "stage_id",
        "question_scope",
        "authorization",
        "provider",
        "model",
        "request_limit",
        "provider_requests_performed",
        "source_item_limit",
        "stop_after_stage",
        "execution_state",
        "result",
        "request_fingerprint",
        "created_at",
        "updated_at",
    }
    if not isinstance(record, dict) or set(record) != required:
        raise _error(
            "PROVIDER_EVIDENCE_SCHEMA_INVALID",
            "Provider evidence execution record has an invalid shape.",
            500,
        )
    if (
        record["schema_name"] != EXECUTION_SCHEMA_NAME
        or record["schema_version"] != SCHEMA_VERSION
        or record["stage_id"] != STAGE_ID
        or record["question_scope"] != QUESTION_SCOPE
        or record["provider"] != PROVIDER_ID
        or record["model"] != MODEL_ID
        or record["request_limit"] != 1
        or record["provider_requests_performed"] != 1
        or record["stop_after_stage"] is not True
        or record["execution_state"] != "COMPLETED"
        or record["result"].get("completed_stage_count") != 1
        or record["result"].get("downstream_stage_count") != 0
        or record["result"].get("next_stage_authorized") is not False
        or record["result"].get("production_package_created") is not False
    ):
        raise _error(
            "PROVIDER_EVIDENCE_SCHEMA_INVALID",
            "Provider evidence execution violates the stop boundary.",
            500,
        )
    _require_sha256(record["source_artifact_fingerprint"], "record.source_artifact_fingerprint")
    _require_sha256(record["request_fingerprint"], "record.request_fingerprint")
    _require_sha256(record["result"]["artifact_fingerprint"], "record.result.artifact_fingerprint")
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


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(
        prefix=path.name + ".",
        suffix=".tmp",
        dir=str(path.parent),
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        raise


def _load_result(run_dir: Path) -> dict[str, Any]:
    artifact_path = run_dir / ARTIFACT_FILENAME
    execution_path = run_dir / EXECUTION_FILENAME
    if not artifact_path.is_file() or not execution_path.is_file():
        raise _error(
            "PROVIDER_EVIDENCE_RESULT_INVALID",
            "The provider evidence directory is incomplete.",
            500,
        )
    try:
        artifact = json.loads(artifact_path.read_text(encoding="utf-8"))
        execution = json.loads(execution_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise _error(
            "PROVIDER_EVIDENCE_RESULT_INVALID",
            "The provider evidence result is malformed.",
            500,
        ) from exc
    validate_historical_evidence_artifact(
        artifact,
        expected_channel_id=execution.get("channel_id"),
        expected_project_id=execution.get("project_id"),
    )
    validate_execution_record(execution)
    if execution["result"]["artifact_fingerprint"] != artifact["artifact_fingerprint"]:
        raise _error(
            "PROVIDER_EVIDENCE_RESULT_INVALID",
            "Execution and artifact fingerprints differ.",
            500,
        )
    return {"execution": execution, "artifact": artifact}


def get_bounded_provider_evidence(
    root: Path | str,
    channel_id: str,
    project_id: str,
) -> dict[str, Any] | None:
    resolved = _resolve_project(Path(root).resolve(), channel_id, project_id)
    run_dir = resolved["project_dir"] / RUN_DIRECTORY
    return _load_result(run_dir) if run_dir.exists() else None


def get_recovery_state(
    root: Path | str,
    channel_id: str,
    project_id: str,
) -> dict[str, Any] | None:
    resolved = _resolve_project(Path(root).resolve(), channel_id, project_id)
    path = resolved["project_dir"] / "research" / RECOVERY_FILENAME
    if not path.is_file():
        return None
    try:
        journal = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {
            "state": "RECOVERY_REQUIRED",
            "reason": "Recovery marker is malformed; manual reconciliation is required.",
        }
    return {
        "state": "RECOVERY_REQUIRED",
        "request_state": journal.get("request_state", "UNKNOWN"),
        "request_fingerprint": journal.get("request_fingerprint"),
        "provider": journal.get("provider"),
        "model": journal.get("model"),
        "request_limit": journal.get("request_limit"),
    }


def build_bounded_provider_evidence_summaries(
    root: Path | str,
    channel_id: str,
) -> list[dict[str, Any]]:
    resolved_root = Path(root).resolve()
    summaries = []
    for bootstrap in channel_project_bootstrap.list_project_bootstraps(
        resolved_root,
        channel_id,
    ):
        project_id = bootstrap["project_id"]
        project_dir = (resolved_root / bootstrap["workspace_path"]).resolve()
        run_dir = project_dir / RUN_DIRECTORY
        summaries.append(
            {
                "project_id": project_id,
                "stage_id": STAGE_ID,
                "expected_artifact_path": ARTIFACT_RELATIVE_PATH,
                "result": _load_result(run_dir) if run_dir.exists() else None,
                "recovery": get_recovery_state(
                    resolved_root,
                    channel_id,
                    project_id,
                ),
            }
        )
    return summaries


def _recovery_error() -> BoundedProviderEvidenceError:
    return _error(
        "PROVIDER_EVIDENCE_RECOVERY_REQUIRED",
        "A provider request may have been consumed. Reconcile the recovery marker before any retry.",
        409,
    )


def execute_bounded_provider_evidence(
    root: Path | str,
    channel_id: str,
    project_id: str,
    command: dict[str, Any],
    *,
    environment: Mapping[str, str] | None = None,
    provider_client: Any | None = None,
    now_iso: str | None = None,
    fail_stage: str | None = None,
) -> dict[str, Any]:
    with _EXECUTION_LOCK:
        resolved_root = Path(root).resolve()
        normalized = _normalize_command(command)
        resolved = _resolve_project(resolved_root, channel_id, project_id)
        request_fingerprint = _fingerprint(
            {
                "channel_id": resolved["channel_id"],
                "project_id": resolved["project_id"],
                **deepcopy(normalized),
            }
        )
        run_dir = resolved["project_dir"] / RUN_DIRECTORY
        research_dir = resolved["project_dir"] / "research"
        recovery_path = research_dir / RECOVERY_FILENAME
        if run_dir.exists():
            existing = _load_result(run_dir)
            if existing["execution"]["request_fingerprint"] != request_fingerprint:
                raise _error(
                    "PROVIDER_EVIDENCE_EXECUTION_CONFLICT",
                    "A conflicting provider evidence execution already exists.",
                    409,
                )
            if recovery_path.exists():
                recovery_path.unlink()
            return existing
        if recovery_path.exists():
            try:
                recovery = json.loads(recovery_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                raise _recovery_error()
            if recovery.get("request_fingerprint") != request_fingerprint:
                raise _error(
                    "PROVIDER_EVIDENCE_EXECUTION_CONFLICT",
                    "A different unresolved provider request already exists.",
                    409,
                )
            raise _recovery_error()
        source = _load_source(
            resolved_root,
            resolved,
            normalized["source_artifact_fingerprint"],
        )
        _verify_workflow(resolved_root, normalized["workflow_binding"])
        runtime_environment = os.environ if environment is None else environment
        if (
            runtime_environment.get(gemini_grounded_search.LIVE_ENABLED_ENV)
            != gemini_grounded_search.LIVE_ENABLED_VALUE
        ):
            raise _error(
                "PROVIDER_EXECUTION_DISABLED",
                f"Provider execution is disabled unless {gemini_grounded_search.LIVE_ENABLED_ENV}=YES.",
                403,
            )
        credential = runtime_environment.get(gemini_grounded_search.CREDENTIAL_ENV)
        if not isinstance(credential, str) or not credential.strip():
            raise _error(
                "RESEARCH_CREDENTIAL_REQUIRED",
                f"A Research-owned {gemini_grounded_search.CREDENTIAL_ENV} input is required.",
                403,
            )
        client = provider_client or gemini_grounded_search.GeminiGroundedSearchClient(
            credential
        )
        if (
            getattr(client, "provider_id", None) != PROVIDER_ID
            or getattr(client, "model_id", None) != MODEL_ID
        ):
            raise _error(
                "EXPLICIT_PROVIDER_MODEL_MISMATCH",
                "Injected provider client does not match the authorized provider and model.",
                409,
            )
        created_at = now_iso or utc_now_iso()
        _validate_timestamp(created_at, "created_at")
        journal = {
            "schema_name": RECOVERY_SCHEMA_NAME,
            "schema_version": SCHEMA_VERSION,
            "channel_id": resolved["channel_id"],
            "project_id": resolved["project_id"],
            "source_artifact_fingerprint": normalized["source_artifact_fingerprint"],
            "request_fingerprint": request_fingerprint,
            "request_state": "REQUEST_IN_FLIGHT",
            "provider": PROVIDER_ID,
            "model": MODEL_ID,
            "question_scope": QUESTION_SCOPE,
            "request_limit": 1,
            "source_item_limit": normalized["source_item_limit"],
            "authorization_reference": normalized["authorization"][
                "authorization_reference"
            ],
            "created_at": created_at,
            "provider_response_sha256": None,
        }
        research_dir.mkdir(parents=True, exist_ok=True)
        try:
            _atomic_write_json(recovery_path, journal)
        except Exception as exc:
            raise _error(
                "PROVIDER_EVIDENCE_PREFLIGHT_WRITE_FAILED",
                "The recovery boundary could not be established before dispatch.",
                500,
            ) from exc
        request_count_before = getattr(client, "request_count", None)
        if isinstance(request_count_before, bool) or not isinstance(
            request_count_before,
            int,
        ):
            recovery_path.unlink(missing_ok=True)
            raise _error(
                "PROVIDER_REQUEST_ACCOUNTING_INVALID",
                "The explicit provider client does not expose integer request accounting.",
                500,
            )
        try:
            response = client.acquire(
                question_scope=QUESTION_SCOPE,
                source_item_limit=normalized["source_item_limit"],
            )
        except gemini_grounded_search.GeminiProviderError as exc:
            if not exc.request_started:
                recovery_path.unlink(missing_ok=True)
                raise _error(exc.code, exc.message, 502) from exc
            raise _recovery_error() from exc
        except Exception as exc:
            raise _recovery_error() from exc
        if getattr(client, "request_count", None) != request_count_before + 1:
            raise _recovery_error()
        if not isinstance(response, gemini_grounded_search.ProviderResponse):
            raise _recovery_error()
        journal["request_state"] = "RESPONSE_RECEIVED"
        journal["provider_response_sha256"] = response.response_sha256
        try:
            _atomic_write_json(recovery_path, journal)
        except Exception as exc:
            raise _recovery_error() from exc
        if fail_stage == "after_provider_response":
            raise _recovery_error()
        completed_at = now_iso or utc_now_iso()
        _validate_timestamp(completed_at, "completed_at")
        try:
            accepted, rejected, unresolved = _structure_evidence(
                response,
                source_item_limit=normalized["source_item_limit"],
                retrieved_at=completed_at,
            )
            artifact = _build_artifact(
                resolved=resolved,
                source=source,
                command=normalized,
                response=response,
                accepted=accepted,
                rejected=rejected,
                unresolved=unresolved,
                created_at=created_at,
                completed_at=completed_at,
            )
            validate_historical_evidence_artifact(
                artifact,
                expected_channel_id=resolved["channel_id"],
                expected_project_id=resolved["project_id"],
            )
            execution = _build_execution(
                resolved=resolved,
                command=normalized,
                artifact=artifact,
                request_fingerprint=request_fingerprint,
                created_at=created_at,
                completed_at=completed_at,
            )
            validate_execution_record(execution)
            staged_dir = Path(
                tempfile.mkdtemp(
                    prefix=f".{Path(RUN_DIRECTORY).name}.",
                    suffix=".staged",
                    dir=str(research_dir),
                )
            )
            try:
                _write_json(staged_dir / ARTIFACT_FILENAME, artifact)
                _write_json(staged_dir / EXECUTION_FILENAME, execution)
                _load_result(staged_dir)
                current_source = _load_source(
                    resolved_root,
                    resolved,
                    normalized["source_artifact_fingerprint"],
                )
                if (
                    current_source["artifact"]["artifact_fingerprint"]
                    != source["artifact"]["artifact_fingerprint"]
                ):
                    raise _error(
                        "STALE_SOURCE_ARTIFACT",
                        "The Research Foundation changed after provider dispatch.",
                        409,
                    )
                if fail_stage == "before_publish":
                    raise OSError("simulated failure before provider evidence publish")
                if run_dir.exists():
                    raise _error(
                        "PROVIDER_EVIDENCE_EXECUTION_CONFLICT",
                        "A provider evidence result appeared during publication.",
                        409,
                    )
                os.replace(staged_dir, run_dir)
            finally:
                shutil.rmtree(staged_dir, ignore_errors=True)
        except BoundedProviderEvidenceError as exc:
            if exc.code == "PROVIDER_EVIDENCE_RECOVERY_REQUIRED":
                raise
            raise _recovery_error() from exc
        except Exception as exc:
            raise _recovery_error() from exc
        recovery_path.unlink(missing_ok=True)
        return _load_result(run_dir)
