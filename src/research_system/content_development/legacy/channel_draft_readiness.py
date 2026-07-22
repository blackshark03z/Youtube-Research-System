from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from ...shared.serialization.json_codec import deterministic_dumps

from . import channel_profile_registry, niche_opportunity_registry, opportunity_review_ledger


SCHEMA_NAME = "shortlisted-opportunity-channel-draft-readiness"
SCHEMA_VERSION = "1.0.0"
PROFILE_CONTRACT_NAME = "channel-profile-registry-view"
PROFILE_CONTRACT_VERSION = "1.0.0"
PROFILE_CONTRACT_PATH = "src/research_system/content_development/legacy/channel_profile_registry.py"
PROFILE_CONTRACT_SYMBOL = "build_channel_profile_registry_view"

PROVENANCE_TYPES = [
    "SOURCE_EVIDENCE",
    "REVIEW_DECISION",
    "CHANNEL_POLICY",
    "WORKFLOW_POLICY",
    "EXISTING_PROFILE_DEFAULT",
    "OWNER_DECISION_REQUIRED",
    "NOT_AVAILABLE",
    "NOT_PROVEN",
]
READINESS_STATES = ["INELIGIBLE", "INCOMPLETE", "READY_FOR_OWNER_REVIEW"]
CONTRACT_FIELDS = [
    "channel_id",
    "channel_slug",
    "youtube_channel_id",
    "display_name",
    "youtube_handle",
    "profile_status",
    "channel_status",
    "workspace_path",
    "metadata_source.channel_json",
    "metadata_source.channel_profile",
    "workflow_binding.workflow_profile_id",
    "workflow_binding.workflow_version",
    "workflow_binding.workflow_definition_sha256",
    "audience_market",
    "content_format",
    "niche_cluster",
    "discovery_policy_summary",
    "production_fit_summary",
    "channel_learnings.status",
    "channel_learnings.path",
    "active_project_count",
    "generic_core",
    "channel_policy",
]
GENERIC_CORE_DEFAULT = [
    "channel identity",
    "workspace",
    "project lifecycle",
    "workflow binding",
    "approval",
    "artifact lineage",
    "Production Package export",
]
OWNER_DECISION_FIELDS = [
    "channel_id",
    "channel_slug",
    "display_name",
    "youtube_channel_id",
    "youtube_handle",
    "audience_market",
    "content_format",
    "niche_cluster",
    "workflow_binding.workflow_profile_id",
    "workflow_binding.workflow_version",
    "workflow_binding.workflow_definition_sha256",
    "approval_to_create_channel_profile",
]
POLICY_CONTEXT_FIELDS = [
    "discovery_policy_summary",
    "production_fit_summary",
    "channel_policy",
    "workflow_binding",
]
NOT_AVAILABLE = "NOT_AVAILABLE"
NOT_CONFIGURED = "NOT_CONFIGURED"
NOT_PROVEN = "NOT_PROVEN"


def _safe_diagnostic(code: str, message: str, source_ref: str | None = None) -> dict[str, str]:
    diagnostic = {"code": code, "message": message}
    if source_ref:
        diagnostic["source_ref"] = source_ref
    return diagnostic


def _profile_contract() -> dict[str, Any]:
    return {
        "name": PROFILE_CONTRACT_NAME,
        "version": PROFILE_CONTRACT_VERSION,
        "path": PROFILE_CONTRACT_PATH,
        "symbol": PROFILE_CONTRACT_SYMBOL,
        "status": "AVAILABLE",
        "supported_fields": CONTRACT_FIELDS,
    }


def _resolve_record(root: Path | str, safe_read_key: str) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    registry = niche_opportunity_registry.build_niche_opportunity_registry_view(root)
    for record in registry.get("records", []):
        if record.get("safe_read_key") == safe_read_key:
            return record, registry
    return None, registry


def _field(
    field_name: str,
    value: Any,
    provenance_type: str,
    source_ref: str,
    evidence_state: str,
    diagnostics: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    return {
        "field_name": field_name,
        "value": value,
        "provenance_type": provenance_type,
        "source_ref": source_ref,
        "evidence_state": evidence_state,
        "diagnostics": diagnostics or [],
    }


def _is_present(value: Any) -> bool:
    if value is None or value == "" or value == [] or value == {}:
        return False
    if isinstance(value, str) and value in {NOT_AVAILABLE, NOT_CONFIGURED, NOT_PROVEN}:
        return False
    if isinstance(value, dict) and value.get("status") in {NOT_AVAILABLE, NOT_CONFIGURED, NOT_PROVEN}:
        return False
    return True


def _policy_notes(record: dict[str, Any], metadata_class: str | None = None) -> list[dict[str, str]]:
    notes = record.get("channel_workflow_policy_notes")
    if not isinstance(notes, list):
        return []
    output: list[dict[str, str]] = []
    for note in notes:
        if not isinstance(note, dict):
            continue
        if metadata_class and note.get("metadata_class") != metadata_class:
            continue
        output.append(
            {
                "label": str(note.get("label") or "Policy"),
                "metadata_class": str(note.get("metadata_class") or "UNKNOWN"),
                "source": str(note.get("source") or NOT_AVAILABLE),
            }
        )
    return output


def _profile_value(profile: dict[str, Any] | None, field_name: str) -> tuple[Any, str, str] | None:
    if not profile:
        return None
    value: Any = profile
    for part in field_name.split("."):
        if not isinstance(value, dict) or part not in value:
            return None
        value = value[part]
    if isinstance(value, dict) and "value" in value:
        source = str(value.get("source") or PROFILE_CONTRACT_PATH)
        return value.get("value"), source, str(value.get("metadata_class") or "EXISTING_PROFILE_DEFAULT")
    return value, PROFILE_CONTRACT_PATH, "EXISTING_PROFILE_DEFAULT"


def _bound_profile(root: Path | str, record: dict[str, Any]) -> tuple[dict[str, Any] | None, dict[str, str] | None]:
    channel_id = record.get("channel_id")
    if not isinstance(channel_id, str) or not channel_id or channel_id in {NOT_AVAILABLE, NOT_CONFIGURED}:
        return None, None
    payload = channel_profile_registry.build_channel_profile_registry_view(root, channel_id=channel_id)
    profiles = payload.get("profiles") if isinstance(payload.get("profiles"), list) else []
    if profiles:
        return profiles[0], None
    if payload.get("status") == "INVALID":
        diagnostic = payload.get("diagnostic") if isinstance(payload.get("diagnostic"), dict) else None
        return None, _safe_diagnostic(
            "BOUND_CHANNEL_PROFILE_UNAVAILABLE",
            diagnostic.get("message", "The bound channel profile could not be read.") if diagnostic else "The bound channel profile could not be read.",
        )
    return None, _safe_diagnostic(
        "BOUND_CHANNEL_PROFILE_UNAVAILABLE",
        "The source opportunity references a channel_id that is not registered as a Channel Profile.",
    )


def _decision_required(field_name: str, message: str) -> dict[str, str]:
    return _safe_diagnostic("OWNER_DECISION_REQUIRED", message, field_name)


def _profile_fields(record: dict[str, Any], profile: dict[str, Any] | None) -> list[dict[str, Any]]:
    source_ref = str(record.get("source_ref") or NOT_AVAILABLE)
    label = record.get("label") or NOT_AVAILABLE
    audience = record.get("audience_or_market") or NOT_AVAILABLE
    production_fit = record.get("production_fit_notes") or NOT_PROVEN
    fields = [
        _field(
            "channel_id",
            NOT_AVAILABLE,
            "OWNER_DECISION_REQUIRED",
            "future channel-creation contract",
            "OWNER_DECISION_REQUIRED",
            [_decision_required("channel_id", "A canonical channel_id must be assigned only by a future owner-approved channel-creation slice.")],
        ),
        _field(
            "channel_slug",
            NOT_AVAILABLE,
            "OWNER_DECISION_REQUIRED",
            "future channel-creation contract",
            "OWNER_DECISION_REQUIRED",
            [_decision_required("channel_slug", "Final channel slug is an owner decision.")],
        ),
        _field(
            "youtube_channel_id",
            NOT_AVAILABLE,
            "OWNER_DECISION_REQUIRED",
            "future YouTube channel binding",
            "OWNER_DECISION_REQUIRED",
            [_decision_required("youtube_channel_id", "No YouTube channel ID is fabricated by the draft preview.")],
        ),
        _field(
            "display_name",
            label,
            "SOURCE_EVIDENCE",
            source_ref,
            "PROPOSAL_ONLY",
            [_decision_required("display_name", "Candidate label is a proposed display name only; the owner must approve the final channel name.")],
        ),
        _field(
            "youtube_handle",
            NOT_AVAILABLE,
            "OWNER_DECISION_REQUIRED",
            "future YouTube channel binding",
            "OWNER_DECISION_REQUIRED",
            [_decision_required("youtube_handle", "No YouTube handle is fabricated by the draft preview.")],
        ),
        _field("profile_status", "NOT_PERSISTED", "NOT_AVAILABLE", PROFILE_CONTRACT_PATH, "NOT_PERSISTED"),
        _field("channel_status", "NOT_PERSISTED", "NOT_AVAILABLE", PROFILE_CONTRACT_PATH, "NOT_PERSISTED"),
        _field("workspace_path", NOT_AVAILABLE, "NOT_AVAILABLE", "future channel workspace", "NOT_AVAILABLE"),
        _field("metadata_source.channel_json", NOT_AVAILABLE, "NOT_AVAILABLE", "future channel metadata", "NOT_AVAILABLE"),
        _field("metadata_source.channel_profile", NOT_AVAILABLE, "NOT_AVAILABLE", "future channel profile", "NOT_AVAILABLE"),
    ]

    workflow = ["workflow_binding.workflow_profile_id", "workflow_binding.workflow_version", "workflow_binding.workflow_definition_sha256"]
    for field_name in workflow:
        profile_value = _profile_value(profile, field_name)
        if profile_value and _is_present(profile_value[0]):
            fields.append(_field(field_name, profile_value[0], "EXISTING_PROFILE_DEFAULT", profile_value[1], "AVAILABLE"))
        else:
            fields.append(
                _field(
                    field_name,
                    NOT_AVAILABLE,
                    "OWNER_DECISION_REQUIRED",
                    "future workflow binding decision",
                    "OWNER_DECISION_REQUIRED",
                    [_decision_required(field_name, "Workflow binding must be explicitly inherited or selected in a future owner-approved slice.")],
                )
            )

    fields.append(
        _field(
            "audience_market",
            audience,
            "SOURCE_EVIDENCE" if _is_present(audience) else "OWNER_DECISION_REQUIRED",
            source_ref if _is_present(audience) else "future channel-profile decision",
            "AVAILABLE" if _is_present(audience) else "OWNER_DECISION_REQUIRED",
            [_decision_required("audience_market", "Evidence can suggest audience context, but final channel audience wording is an owner decision.")],
        )
    )

    for field_name in ("content_format", "niche_cluster", "discovery_policy_summary"):
        profile_value = _profile_value(profile, field_name)
        if profile_value and _is_present(profile_value[0]):
            provenance = "WORKFLOW_POLICY" if profile_value[2] == "WORKFLOW_POLICY" else "CHANNEL_POLICY"
            fields.append(_field(field_name, profile_value[0], provenance, profile_value[1], "POLICY_CONTEXT_ONLY"))
        elif field_name == "niche_cluster" and _is_present(label):
            fields.append(
                _field(
                    field_name,
                    label,
                    "SOURCE_EVIDENCE",
                    source_ref,
                    "PROPOSAL_ONLY",
                    [_decision_required("niche_cluster", "Candidate label is a niche-cluster proposal only; the owner must approve the final profile value.")],
                )
            )
        elif field_name == "discovery_policy_summary" and _policy_notes(record):
            fields.append(_field(field_name, _policy_notes(record), "WORKFLOW_POLICY", "niche_opportunity_registry.policy_context", "POLICY_CONTEXT_ONLY"))
        else:
            fields.append(
                _field(
                    field_name,
                    NOT_AVAILABLE,
                    "OWNER_DECISION_REQUIRED",
                    "future channel-profile decision",
                    "OWNER_DECISION_REQUIRED",
                    [_decision_required(field_name, "This Channel Profile field needs an explicit owner decision.")],
                )
            )

    if _is_present(production_fit):
        fields.append(_field("production_fit_summary", production_fit, "SOURCE_EVIDENCE", source_ref, "AVAILABLE"))
    else:
        profile_value = _profile_value(profile, "production_fit_summary")
        if profile_value and _is_present(profile_value[0]):
            fields.append(_field("production_fit_summary", profile_value[0], "CHANNEL_POLICY", profile_value[1], "POLICY_CONTEXT_ONLY"))
        else:
            fields.append(_field("production_fit_summary", NOT_PROVEN, "NOT_PROVEN", source_ref, NOT_PROVEN))

    fields.extend(
        [
            _field("channel_learnings.status", NOT_AVAILABLE, "NOT_AVAILABLE", "future channel workspace", "NOT_AVAILABLE"),
            _field("channel_learnings.path", NOT_AVAILABLE, "NOT_AVAILABLE", "future channel workspace", "NOT_AVAILABLE"),
            _field("active_project_count", NOT_AVAILABLE, "NOT_AVAILABLE", "future channel workspace", "NOT_AVAILABLE"),
            _field("generic_core", GENERIC_CORE_DEFAULT, "EXISTING_PROFILE_DEFAULT", PROFILE_CONTRACT_PATH, "AVAILABLE"),
            _field("channel_policy", _policy_notes(record, "CHANNEL_POLICY"), "CHANNEL_POLICY", "niche_opportunity_registry.policy_context", "POLICY_CONTEXT_ONLY"),
        ]
    )
    return fields


def _proposed_profile(fields: list[dict[str, Any]]) -> dict[str, Any]:
    return {field["field_name"]: field["value"] for field in fields}


def _review_lineage(review: dict[str, Any], current_source_fingerprint: str | None) -> dict[str, Any]:
    latest = review.get("latest_event") if isinstance(review.get("latest_event"), dict) else None
    review_fingerprint = latest.get("source_snapshot_fingerprint") if latest else None
    changed = bool(latest and current_source_fingerprint and review_fingerprint != current_source_fingerprint)
    return {
        "projected_state": review.get("current_state") or "PENDING_REVIEW",
        "latest_event_id": latest.get("event_id") if latest else None,
        "reviewer": latest.get("reviewer") if latest else None,
        "reason": latest.get("reason") if latest else None,
        "reviewed_at": latest.get("reviewed_at") if latest else None,
        "review_source_fingerprint": review_fingerprint,
        "current_source_fingerprint": current_source_fingerprint,
        "source_evidence_changed_since_review": changed,
        "shortlisted_semantics": "Selected for further evaluation, not approved for channel creation.",
    }


def _source_opportunity(record: dict[str, Any] | None, safe_read_key: str, source_fingerprint: str | None) -> dict[str, Any]:
    return {
        "safe_read_key": safe_read_key,
        "source_type": record.get("source_type") if record else None,
        "opportunity_id": record.get("opportunity_id") if record else None,
        "label": record.get("label") if record else None,
        "source_ref": record.get("source_ref") if record else None,
        "source_fingerprint": source_fingerprint,
        "identity_status": record.get("identity_status") if record else "MISSING",
        "opportunity_level": record.get("opportunity_level") if record else "UNKNOWN",
    }


def _draft_fingerprint(payload: dict[str, Any]) -> str:
    material = {
        "schema_name": SCHEMA_NAME,
        "schema_version": SCHEMA_VERSION,
        "profile_contract": payload["profile_contract"],
        "source_opportunity": payload["source_opportunity"],
        "review_lineage": payload["review_lineage"],
        "proposed_channel_profile": payload["proposed_channel_profile"],
        "field_provenance": payload["field_provenance"],
    }
    return hashlib.sha256(deterministic_dumps(material).encode("utf-8")).hexdigest().upper()


def _ineligible_payload(
    *,
    safe_read_key: str,
    record: dict[str, Any] | None,
    review: dict[str, Any] | None,
    diagnostic: dict[str, str],
    diagnostics: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    source_fingerprint = review.get("current_source_fingerprint") if review else None
    payload = {
        "read_only": True,
        "write_actions": [],
        "schema_name": SCHEMA_NAME,
        "schema_version": SCHEMA_VERSION,
        "draft_identity": "NOT_PERSISTED",
        "draft_status": "INELIGIBLE",
        "eligible": False,
        "eligibility": {"eligible": False, "status": "INELIGIBLE", "diagnostic": diagnostic},
        "diagnostic": diagnostic,
        "diagnostics": diagnostics or [diagnostic],
        "source_opportunity": _source_opportunity(record, safe_read_key, source_fingerprint),
        "review_lineage": _review_lineage(review or {}, source_fingerprint),
        "proposed_channel_profile": {},
        "field_provenance": [],
        "readiness": {
            "overall_state": "INELIGIBLE",
            "required_fields": [],
            "missing_required_fields": [],
            "owner_decision_fields": [],
            "policy_context_fields": [],
            "blockers": [diagnostic],
            "warnings": [],
        },
        "draft_fingerprint": None,
        "profile_contract": _profile_contract(),
        "profile_contract_version": PROFILE_CONTRACT_VERSION,
        "provenance_types": PROVENANCE_TYPES,
        "readiness_states": READINESS_STATES,
        "no_write_actions": True,
    }
    return payload


def _eligibility(root: Path | str, safe_read_key: str) -> tuple[bool, dict[str, Any] | None, dict[str, Any] | None, dict[str, str] | None, list[dict[str, str]]]:
    record, registry = _resolve_record(root, safe_read_key)
    registry_diagnostics = list(registry.get("diagnostics") or [])
    if record is None:
        if registry.get("status") == "INVALID":
            diagnostic = _safe_diagnostic("SOURCE_INVALID", "Source opportunity evidence is invalid.")
        else:
            diagnostic = _safe_diagnostic("OPPORTUNITY_NOT_FOUND", "The requested opportunity read key was not found.")
        return False, record, None, diagnostic, registry_diagnostics + [diagnostic]
    if registry.get("status") == "INVALID":
        diagnostic = _safe_diagnostic("SOURCE_INVALID", "Source opportunity evidence is invalid.", record.get("source_ref"))
        return False, record, None, diagnostic, registry_diagnostics + [diagnostic]
    if record.get("opportunity_level") != "NICHE_LEVEL":
        diagnostic = _safe_diagnostic("NOT_NICHE_LEVEL", "Only NICHE_LEVEL opportunities can produce a Channel Profile draft preview.", record.get("source_ref"))
        return False, record, None, diagnostic, registry_diagnostics + [diagnostic]
    if record.get("identity_status") != "PRESENT" or not record.get("opportunity_id"):
        diagnostic = _safe_diagnostic("IDENTITY_MISSING", "A persisted market_candidate_id is required for channel draft readiness.", record.get("source_ref"))
        return False, record, None, diagnostic, registry_diagnostics + [diagnostic]
    if record.get("source_type") != "MARKET_CANDIDATE":
        diagnostic = _safe_diagnostic("SOURCE_INVALID", "Only MARKET_CANDIDATE records are eligible for channel draft readiness.", record.get("source_ref"))
        return False, record, None, diagnostic, registry_diagnostics + [diagnostic]

    review = opportunity_review_ledger.build_review_view(root, safe_read_key)
    review_diagnostics = list(review.get("diagnostics") or [])
    if review.get("status") == "INVALID":
        diagnostic = _safe_diagnostic("LEDGER_INVALID", "Opportunity review ledger is invalid.")
        return False, record, review, diagnostic, registry_diagnostics + review_diagnostics + [diagnostic]
    latest = review.get("latest_event") if isinstance(review.get("latest_event"), dict) else None
    if review.get("current_state") == "SHORTLISTED" and latest is None:
        diagnostic = _safe_diagnostic("REVIEW_EVENT_MISSING", "SHORTLISTED draft readiness requires the latest review event.", record.get("source_ref"))
        return False, record, review, diagnostic, registry_diagnostics + review_diagnostics + [diagnostic]
    if review.get("current_state") != "SHORTLISTED":
        diagnostic = _safe_diagnostic("NOT_SHORTLISTED", "Only SHORTLISTED opportunities can produce a Channel Profile draft preview.", record.get("source_ref"))
        diagnostics = registry_diagnostics + review_diagnostics + [diagnostic]
        if latest is None:
            diagnostics.append(_safe_diagnostic("REVIEW_EVENT_MISSING", "No review event has been recorded for this opportunity.", record.get("source_ref")))
        return False, record, review, diagnostic, diagnostics
    return True, record, review, None, registry_diagnostics + review_diagnostics


def build_channel_draft_readiness_view(root: Path | str, safe_read_key: str) -> dict[str, Any]:
    eligible, record, review, diagnostic, diagnostics = _eligibility(root, safe_read_key)
    if not eligible:
        return _ineligible_payload(safe_read_key=safe_read_key, record=record, review=review, diagnostic=diagnostic or _safe_diagnostic("INELIGIBLE", "Opportunity is ineligible."), diagnostics=diagnostics)
    assert record is not None
    assert review is not None

    current_source_fingerprint = review.get("current_source_fingerprint")
    profile, profile_diagnostic = _bound_profile(root, record)
    fields = _profile_fields(record, profile)
    proposed_profile = _proposed_profile(fields)
    review_lineage = _review_lineage(review, current_source_fingerprint)
    source_opportunity = _source_opportunity(record, safe_read_key, current_source_fingerprint)
    warnings: list[dict[str, str]] = []
    blockers: list[dict[str, str]] = []
    missing_required_fields: list[str] = []

    if profile_diagnostic:
        warnings.append(profile_diagnostic)
    if review_lineage["source_evidence_changed_since_review"]:
        warnings.append(
            _safe_diagnostic(
                "SOURCE_EVIDENCE_CHANGED_SINCE_REVIEW",
                "Source opportunity evidence changed after the latest SHORTLISTED review event; review history was not rewritten.",
                record.get("source_ref"),
            )
        )

    required_fields = ["source_opportunity.opportunity_id", "source_opportunity.label", "source_opportunity.source_fingerprint", "review_lineage.latest_event_id", "demand_evidence_summary"]
    if not _is_present(record.get("label")):
        missing_required_fields.append("source_opportunity.label")
    if not _is_present(record.get("demand_evidence_summary")):
        missing_required_fields.append("demand_evidence_summary")
    if not _is_present(current_source_fingerprint):
        missing_required_fields.append("source_opportunity.source_fingerprint")
    if not _is_present(review_lineage.get("latest_event_id")):
        missing_required_fields.append("review_lineage.latest_event_id")
    for field_name in missing_required_fields:
        blockers.append(_safe_diagnostic("MISSING_REQUIRED_FIELD", f"{field_name} is required for owner review."))

    for evidence_key, code, message in [
        ("competition_evidence_summary", "COMPETITION_EVIDENCE_MISSING", "Competition evidence is missing or not configured."),
        ("trend_freshness_evidence", "TREND_FRESHNESS_EVIDENCE_MISSING", "Trend/freshness evidence is missing or not configured."),
    ]:
        if not _is_present(record.get(evidence_key)):
            warnings.append(_safe_diagnostic(code, message, record.get("source_ref")))
    if not _is_present(record.get("production_fit_notes")):
        warnings.append(_safe_diagnostic("PRODUCTION_FIT_NOT_PROVEN", "Production fit is not proven by the source evidence.", record.get("source_ref")))
    if record.get("linked_topic_candidate_count") in {0, NOT_AVAILABLE}:
        warnings.append(_safe_diagnostic("LINKED_TOPIC_CANDIDATES_MISSING", "No linked topic candidates are available for this niche opportunity.", record.get("source_ref")))
    raw_scores = record.get("raw_persisted_scores") if isinstance(record.get("raw_persisted_scores"), list) else []
    if any(isinstance(item, dict) and item.get("methodology") == NOT_PROVEN for item in raw_scores):
        warnings.append(_safe_diagnostic("SCORE_METHODOLOGY_NOT_PROVEN", "Persisted score methodology is not recorded.", record.get("source_ref")))

    overall_state = "INCOMPLETE" if blockers else "READY_FOR_OWNER_REVIEW"
    payload = {
        "read_only": True,
        "write_actions": [],
        "schema_name": SCHEMA_NAME,
        "schema_version": SCHEMA_VERSION,
        "draft_identity": "NOT_PERSISTED",
        "draft_status": overall_state,
        "eligible": True,
        "eligibility": {"eligible": True, "status": "ELIGIBLE", "diagnostic": None},
        "diagnostic": blockers[0] if blockers else None,
        "diagnostics": diagnostics + blockers + warnings,
        "source_opportunity": source_opportunity,
        "review_lineage": review_lineage,
        "proposed_channel_profile": proposed_profile,
        "field_provenance": fields,
        "readiness": {
            "overall_state": overall_state,
            "required_fields": required_fields,
            "missing_required_fields": missing_required_fields,
            "owner_decision_fields": OWNER_DECISION_FIELDS,
            "policy_context_fields": POLICY_CONTEXT_FIELDS,
            "blockers": blockers,
            "warnings": warnings,
            "ready_for_owner_review_semantics": "Draft is ready for owner review, not for automatic creation.",
        },
        "draft_fingerprint": "",
        "profile_contract": _profile_contract(),
        "profile_contract_version": PROFILE_CONTRACT_VERSION,
        "provenance_types": PROVENANCE_TYPES,
        "readiness_states": READINESS_STATES,
        "no_write_actions": True,
    }
    payload["draft_fingerprint"] = _draft_fingerprint(payload)
    return payload
